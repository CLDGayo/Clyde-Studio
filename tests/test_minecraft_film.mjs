// node tests/test_minecraft_film.mjs
import assert from 'node:assert/strict'
import {cinematicLook,focusAtFrame} from '../scripts/minecraft_cinematic.mjs'
import {setFocusLens} from '../scripts/minecraft_film.mjs'

const rows=[[102,2,.012],[106,4,.006]]
const first={distance:2,opening:.012},last={distance:4,opening:.006}
assert.deepEqual(focusAtFrame(rows,100),first)
assert.deepEqual(focusAtFrame(rows,104),{distance:3,opening:.008})
assert.deepEqual(focusAtFrame(rows,106),last)
assert.deepEqual(focusAtFrame(rows,109),last)
assert.deepEqual(focusAtFrame([rows[0]],109),first)
assert.equal(focusAtFrame(undefined,110),null)
assert.throws(()=>focusAtFrame(rows,undefined),/frame/)
for(const bad of [[],[[1,2,0]],[[1,Infinity,.02]],rows.slice().reverse()])
  assert.throws(()=>focusAtFrame(bad,120),/focus/)
assert.throws(()=>cinematicLook({}, {id:'kreelux-minecraft-hrr3-x64-v2'}, {quality:'film'}),/v3/)
assert.throws(()=>cinematicLook({}, {id:'kreelux-minecraft-hrr3-sp2-x64-v3'}, {quality:'typo'}),/quality/)

// A rotated camera with half-scale in world XY has the same effective lens as a 2x zoom.
const camera=(scale=1,zoom=1)=>({
  matrixWorld:{elements:[0,scale,0,0,-scale,0,0,0,0,0,1,0,0,0,0,1]},
  projectionMatrix:{elements:[0,0,0,0,0,2*zoom]}
})
const size={x:1080,y:1920}
const lens={set(...args){this.values=args;return args}}
const native=setFocusLens(lens,camera(),size,first)
assert.equal(native[0],.5)
assert.ok(Math.abs(native[1]-11.52)<1e-8)
assert.ok(Math.abs(native[2]-9.72)<1e-8)
assert.deepEqual(setFocusLens(lens,camera(.5),size,first),setFocusLens(lens,camera(1,2),size,first))
assert.deepEqual(setFocusLens(lens,camera(),{x:270,y:480},first),[native[0],native[1]/4,native[2]/4])
assert.throws(()=>setFocusLens(lens,camera(0),size,first),/scale/)
setFocusLens(lens,camera(),size,null)
assert.deepEqual(lens.values,[0,0,0])
console.log('PASS: per-shot focus, zoom, native and quarter buffers, sharp reset, invalid input')
