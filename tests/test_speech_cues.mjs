import test from 'node:test'
import assert from 'node:assert/strict'
import { speechCues } from '../scripts/speech_cues.mjs'

const w = (word, start, end) => ({word, start, end})
const p = (phone, start, end) => ({phone, start, end})
const at = (rows, frame) => rows.findLast(c => c.frame <= frame).mouth

test('silence and clipped endpoints', () => {
  assert.deepEqual(speechCues([]), [{frame:1,mouth:3}])
  assert.deepEqual(speechCues([w('oo',0,1)],{firstFrame:10,endFrame:12}),[{frame:10,mouth:7}])
  assert.deepEqual(speechCues([w('oo',1,2)],{firstFrame:10,endFrame:12}),[{frame:10,mouth:3}])
  assert.deepEqual(speechCues([w('a',0,0.01)]), [{frame:1,mouth:4},{frame:2,mouth:3}])
})

for (const fps of [24,30,60]) test('holds, lip closure and restarts at '+fps+' fps',()=>{
  const words=[w('baby',0,0.8),w('tooth,',0.8,1.4),w('go',2,2.25),w('go!',2.25,2.5),w('aaa',3,8)]
  const config={fps,firstFrame:11}
  const cues=speechCues(words,config)
  assert.deepEqual(cues,speechCues(words,config))
  for (const [i,c] of cues.entries()) {
    assert.ok(Number.isInteger(c.frame)&&c.mouth>=3&&c.mouth<=10)
    if(i) assert.ok(c.frame>cues[i-1].frame&&c.mouth!==cues[i-1].mouth)
  }
  assert.equal(at(cues,11),3)
  assert.ok(cues.some(c=>c.mouth===7))
  assert.ok(cues.some(c=>c.mouth===9))
  assert.equal(at(cues,11+fps*1.5),3)
  assert.equal(at(cues,11+fps*2.2),6)
  assert.equal(at(cues,11+fps*4),4)
  assert.equal(cues.filter(c=>c.frame>=11+fps*3).length,2)
  assert.deepEqual(cues.at(-1),{frame:11+fps*8,mouth:3})
})

test('timed phones override text and audio silence, return to the base word',()=>{
  const phones=['M','AE1','IY','OW0','UW','F','TH','S','SIL'].map((phone,i)=>p(phone,i/4,(i+1)/4))
  const rows=speechCues([], {phones,samples:new Float32Array(3000),sampleRate:1000})
  assert.deepEqual(rows.map(c=>c.mouth),[3,4,5,6,7,8,9,10,3])
  assert.deepEqual(speechCues([w('a',0,1)],{phones:[p('v',.25,.5)]}),
    [{frame:1,mouth:4},{frame:7,mouth:8},{frame:13,mouth:4},{frame:25,mouth:3}])
})

test('audio closes actual silence, ignores a short dropout and stays shut outside words',()=>{
  const samples=new Float32Array(4800).fill(.25)
  samples.fill(0,1200,2400).fill(0,2880,2920)
  const rows=speechCues([w('aaa',0,1.5)],{samples,sampleRate:2400})
  assert.deepEqual(rows,[{frame:1,mouth:4},{frame:13,mouth:3},{frame:25,mouth:4},{frame:37,mouth:3}])
  assert.deepEqual(speechCues([w('a',0,1)],{samples:new Float32Array(2400),sampleRate:2400}),[{frame:1,mouth:3}])
})

test('rejects invalid timing and corrupt data',()=>{
  for(const words of [null,[{}],[w('x',-.1,1)],[w('a',1,1)],[w('x',1,Infinity)],[w('x',1,2),w('z',0,.9)]])
    assert.throws(()=>speechCues(words))
  for(const opts of [{firstFrame:1.2},{endFrame:0},{fps:0},{fps:NaN},{phones:[p('???',0,1)]},
    {samples:new Float32Array(20)},{samples:[1],sampleRate:24},{samples:Float32Array.of(NaN),sampleRate:24}])
    assert.throws(()=>speechCues([],opts))
})

test('a shared end and start frame does not truncate a gesture to a flash',()=>{
  const rows=speechCues([w('around',0,.392),w('here',.392,.805),w('with',.805,1.023)])
  for (let i=1;i<rows.length;i++) assert.ok(rows[i].frame-rows[i-1].frame>=2)
})
