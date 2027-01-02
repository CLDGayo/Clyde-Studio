// Original Actions & Stuff 1.13 sound assets. Keep every Ogg, even if it has
// no definition. Read the signed-off pack via the shared verified loader.
import assert from 'node:assert/strict'
import {execFile} from 'node:child_process'
import {openPack,installFiles,sha} from './actions_motion.mjs'

const rate=48000, channels=2
function measure(bytes,source){
  // Match the effects mixer's native-rate decode before pitch and gain.
  const args=['-nostdin','-v','error','-xerror','-protocol_whitelist','pipe',
    '-f','ogg','-i','pipe:0','-map','0:a:0','-ar',String(rate),'-ac',String(channels),'-f','f32le','pipe:1']
  return new Promise((resolve,reject)=>{
    const job=execFile('ffmpeg',args,{encoding:'buffer',timeout:30000,maxBuffer:128*1024*1024},(err,pcm)=>{
      if(err)return reject(Error(source+' '+err.message))
      try{
        assert(pcm.length && pcm.length%(channels*4)===0,'Empty or incomplete PCM '+source)
        let peak=0
        for(let i=0;i<pcm.length;i+=4)peak=Math.max(peak,Math.abs(pcm.readFloatLE(i)))
        assert(Number.isFinite(peak),'Invalid PCM '+source)
        let first=0
        while(first<pcm.length&&Math.abs(pcm.readFloatLE(first))<peak*.01)first+=4
        const samples=pcm.length/(channels*4)
        const onset=Math.floor(first/(channels*4))
        assert(onset<samples,'Invalid onset '+source)
        resolve({samples,onset,silent:peak===0})
      }catch(error){reject(error)}
    })
    job.stdin.on('error',reject)
    job.stdin.end(bytes)
  })
}

async function run(){
  const [op='verify',...rest]=process.argv.slice(2)
  assert(['build','verify'].includes(op)&&!rest.length,'Use build or verify')
  const {resources,pack,raw}=openPack()
  const files=new Map()
  const sounds=resources.files.filter(r=>/\.ogg$/i.test(r.path)).map(({path:source,sha256,size:bytes})=>{
    const name=/^sounds\/oreville\/ans\/([a-z0-9_]+)\.ogg$/.exec(source)?.[1]
    assert(name,'Unexpected sound path '+source)
    const file='files/'+name+'.ogg'
    assert(!files.has(file),'Duplicate sound '+file)
    const data=raw(source)
    assert.equal(data.toString('ascii',0,4),'OggS',source)
    files.set(file,data)
    return {id:'ans:'+name,file,source,sha256,bytes}
  })
  assert.equal(sounds.length,958)
  // Decode in bounded parallel batches. Keep the original source order so
  // separate builds on the same decoder produce identical index bytes.
  for(let i=0;i<sounds.length;i+=4)await Promise.all(sounds.slice(i,i+4).map(async row=>{
    Object.assign(row,await measure(files.get(row.file),row.source))
  }))
  const bank={schema:'kreelux-actions-sounds-v1',pack,rate,channels,
    measurement:'FFmpeg stereo f32le. Samples and zero-based onset use 48000 Hz sample frames before pitch or gain. Onset is the first frame where either channel reaches 1% of absolute clip peak (-40 dB relative). Digital silence has silent=true and onset=0.',
    sounds}
  const index=Buffer.from(JSON.stringify(bank)+'\n')
  files.set('bank.json',index)
  files.set('bank.sha256',Buffer.from([...files].map(([path,bytes])=>sha(bytes)+'  '+path+'\n').join('')))
  const entries=new Map([...files].map(([path,bytes])=>['sounds-v1/'+path,bytes]))
  const added=installFiles(entries,op==='build')
  console.log(JSON.stringify({verified:true,added,bankSha:sha(index),sounds:sounds.length,
    samples:sounds.reduce((n,s)=>n+s.samples,0),silent:sounds.filter(s=>s.silent).map(s=>s.id),
    leadingFrames:sounds.filter(s=>s.onset>0).length,maxOnset:Math.max(...sounds.map(s=>s.onset))}))
}

run().catch(error=>{console.error(error.message);process.exitCode=1})
