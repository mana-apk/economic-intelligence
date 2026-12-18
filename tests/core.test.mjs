import {test} from 'node:test';import assert from 'node:assert/strict';import {pages} from '../src/data.js';import {isMetric,isCurrent,expireAt,rowsFrom,setToken,clearToken,signedIn} from '../src/api.js';
const now=Date.now(),stamp=x=>new Date(x).toISOString(),q={id:'fixture',en:'Fixture',fa:'آزمایشی',unit:'USD',source:'fixture',value:1,validation:'source_checked',observationDate:stamp(now-1000),expiresAt:stamp(now+299000),historical:false};
test('23 unique translated pages',()=>{assert.equal(pages.length,23);assert.equal(new Set(pages.map(x=>x[0])).size,23);assert.ok(pages.every(p=>p[1]&&p[2]))});
test('valid, expired, future and historical quotes',()=>{assert.ok(isCurrent(q,now));assert.ok(!isCurrent(q,now+300000));assert.ok(!isCurrent({...q,observationDate:stamp(now+1)},now));assert.ok(!isCurrent({...q,historical:true},now));assert.ok(!isCurrent({...q,expiresAt:stamp(now+300000)},now))});
test('reject malformed values and validation status',()=>{assert.ok(!isMetric({...q,value:NaN}));assert.ok(!isMetric({...q,validation:'unverified'}));assert.ok(!isMetric({...q,observationDate:'unknown'}))});
test('monotonic conservative expiry',()=>{assert.equal(expireAt(stamp(now+1000),stamp(now),50),1050);assert.equal(expireAt(stamp(now-1000),stamp(now),50),50)});
test('memory-only session and validation',()=>{setToken('fixture',30);assert.ok(signedIn());clearToken();assert.ok(!signedIn());assert.throws(()=>setToken('x',-1))});
test('strict response shape',()=>{assert.deepEqual(rowsFrom({items:[]}),[]);assert.throws(()=>rowsFrom({data:[]}))});
