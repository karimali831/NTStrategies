"""Atlas v3: fixed 15-minute range quantiles, no trading policy."""
import argparse, hashlib, io, json, zipfile
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from scipy.stats import spearmanr
from threadpoolctl import threadpool_limits
CONTRACTS=['ES 12-23','ES 03-24','ES 06-24','ES 09-24','ES 12-24','ES 03-25','ES 06-25']
MODELS=('unscaled_time','scale_global','scale_time','boost_local','boost_context')
SEED=816

def load(path):
    with zipfile.ZipFile(path) as z:
        r=json.loads(z.read('edgelab-opportunity-atlas-v2.1.json'))
        if r['schema']!='edgelab-opportunity-atlas-v2.1' or r['horizons_seconds']!=[60,300,900,1800,3600] or r['reserved_contract_not_evaluated']!='ES 09-25' or [s['contract'] for s in r['sources']]!=CONTRACTS:
            raise ValueError('unexpected source schema or coverage')
        data=[]
        for s in r['sources']:
            raw=z.read(s['file'])
            if hashlib.sha256(raw).hexdigest()!=s['sha256']: raise ValueError('source hash mismatch')
            with np.load(io.BytesIO(raw),allow_pickle=False) as a:
                d={k:a[k] for k in ('ts','session','minute','scale','local','context','status','path_ticks')}
            n=s['observations']
            if d['local'].shape!=(n,47) or d['context'].shape!=(n,27) or d['path_ticks'].shape!=(n,5,3) or d['status'].shape!=(n,5) or len(d['ts'])!=n or not np.all(np.diff(d['ts'])>0): raise ValueError('invalid shape or time order')
            if not all(np.isfinite(d[k]).all() for k in ('scale','local','context')) or np.any(d['scale']<1): raise ValueError('invalid features')
            if np.any((d['status']<0)|(d['status']>4)) or np.any((d['minute']<0)|(d['minute']>=330)): raise ValueError('invalid status or minute')
            p=d['path_ticks'][:,2]; valid=d['status'][:,2]==0
            if np.any(p[valid,1:]<0) or np.any(p[valid,0]>p[valid,1]) or np.any(p[valid,0]<-p[valid,2]): raise ValueError('invalid excursions')
            if data and data[-1]['ts'][-1]+3610_000_000_000>=d['ts'][0]-3600_000_000_000: raise ValueError('overlap across contracts')
            d['y']=p[:,1]+p[:,2];d['valid']=valid;data.append(d)
    return r,data

def features(d,context=False):
    return np.column_stack((d['local'],d['context'])) if context else d['local']

def predict(train,test,q):
    m=np.concatenate([d['minute'][d['valid']] for d in train]); y=np.concatenate([d['y'][d['valid']] for d in train]); scale=np.concatenate([d['scale'][d['valid']] for d in train]); norm=y/scale
    p={k:np.zeros(len(test['ts'])) for k in MODELS}
    p['scale_global']=np.quantile(norm,q)*test['scale']
    for bucket in range(11):
        a=m//30==bucket;b=test['minute']//30==bucket
        if a.sum()<50: raise ValueError('insufficient time-bucket support')
        p['unscaled_time'][b]=np.quantile(y[a],q);p['scale_time'][b]=np.quantile(norm[a],q)*test['scale'][b]
    for context in (False,True):
        x=np.concatenate([features(d,context)[d['valid']] for d in train]); z=features(test,context)
        model=HistGradientBoostingRegressor(loss='quantile',quantile=q,max_iter=100,max_leaf_nodes=15,min_samples_leaf=200,l2_regularization=10.,learning_rate=.05,early_stopping=False,random_state=SEED)
        model.fit(x,norm);p['boost_context' if context else 'boost_local']=np.maximum(0,model.predict(z)*test['scale'])
    return p

def loss(y,p,q):
    e=y-p;return np.maximum(q*e,(q-1)*e)

def metrics(y,p,q):
    return {'n':len(y),'pinball_ticks':float(loss(y,p,q).mean()),'mae_ticks':float(np.abs(y-p).mean()),'mean_forecast_ticks':float(p.mean()),'mean_actual_ticks':float(y.mean()),'coverage_le':float(np.mean(y<=p)), 'coverage_lt':float(np.mean(y<p)), 'spearman':float(spearmanr(y,p).statistic)}

def interval(folds,q,model,base='scale_time'):
    rng=np.random.default_rng(SEED); sums=np.zeros(4000);counts=np.zeros(4000)
    for d,p in folds:
        v=d['valid'];days=np.unique(d['session']);diff=loss(d['y'],p[base],q)-loss(d['y'],p[model],q)
        a=np.array([diff[v&(d['session']==s)].sum() for s in days]);n=np.array([(v&(d['session']==s)).sum() for s in days]);N=len(days)
        ids=((rng.integers(0,N,size=(4000,(N+4)//5))[:,:,None]+np.arange(5))%N).reshape(4000,-1)[:,:N]
        sums+=a[ids].sum(axis=1);counts+=n[ids].sum(axis=1)
    return np.percentile(sums[counts>0]/counts[counts>0],[2.5,50,97.5]).tolist()

def run(archive,output):
    r,data=load(archive);out={'schema':'edgelab-opportunity-atlas-v3','source_archive_sha256':hashlib.sha256(Path(archive).read_bytes()).hexdigest(),'source_manifest_sha256':r['manifest_sha256'],'source_audit_sha256':r['audit_sha256'],'source_revision':r['revision'],'sources':[{k:s[k] for k in ('contract','sha256','observations')} for s in r['sources']], 'target':'15m high-low range ticks from up+down excursions, conditional on observed reference entry/exit','status':'REUSED_DEVELOPMENT_RANGE_ONLY','reserved_contract_not_evaluated':'ES 09-25','quantiles':[.5,.8],'model_fits':16,'cost_sensitivities_usd':[17,30,55],'results':{}}
    with threadpool_limits(limits=4):
        for q in (.5,.8):
            folds=[];records=[]
            for k in range(3,7):
                d=data[k];p=predict(data[:k],d,q);v=d['valid'];folds.append((d,p));records.append({'contract':CONTRACTS[k],'observed':int(v.sum()),'excluded_status':{str(s):int((d['status'][:,2]==s).sum()) for s in range(1,5)},'models':{m:metrics(d['y'][v],p[m][v],q) for m in MODELS}})
                print('completed',q,CONTRACTS[k],flush=True)
            y=np.concatenate([d['y'][d['valid']] for d,p in folds]);pred={m:np.concatenate([p[m][d['valid']] for d,p in folds]) for m in MODELS}
            agg={m:metrics(y,pred[m],q) for m in MODELS}
            out['results'][str(q)]={'folds':records,'aggregate':agg,'paired_pinball_improvement_vs_scale_time':{m:{'mean_ticks':agg['scale_time']['pinball_ticks']-agg[m]['pinball_ticks'],'five_session_block_interval':interval(folds,q,m)} for m in ('boost_local','boost_context')}}
    out['notes']=['Fixed 15-minute target; no direction prediction, trade simulation or threshold search. Range is not capturable profit and not a directional stop distance.','Train only on earlier contracts, observed outcomes only; no-entry and unknown omitted, counts explicit. Same reused development data as v2.1, not fresh validation.','Quantile regression targets range divided by causal mean minute range; forecasts rescaled to ticks. Controls use training-only empirical quantiles.','Primary median pinball vs scale/time baseline; 80th percentile secondary risk diagnostic. Intervals are descriptive five-session circular block resampling within folds, not corrected for multiple comparisons.','Cost scenarios recorded for future execution experiments only; no costs applied to range forecasts. No drawdown or annual return claim.']
    Path(output).write_text(json.dumps(out,indent=2,allow_nan=False),encoding='utf-8');return out

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--archive',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args();run(a.archive,a.output)
