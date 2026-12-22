// Integer mouth keys for one speaker. ARPAbet timing takes priority over an
// approximate English spelling pass. States 0–2 remain the legacy selectors.
const visemes = new Map()
for (const [id, phones] of [
  [3,'M B P SIL SP PAUSE'], [4,'AA AE AH AW AY'], [5,'EH EY IH IY Y'],
  [6,'AO OW OY'], [7,'UW UH W'], [8,'F V'], [9,'L TH DH'],
  [10,'AX CH D ER G HH JH K N NG R S SH T Z ZH']
]) for (const phone of phones.split(' ')) visemes.set(phone,id)

function phoneShape(phone) {
  const shape=visemes.get(phone.trim().toUpperCase().replace(/[012]$/,''))
  if (!shape) throw Error('Unknown ARPAbet phone '+phone)
  return shape
}

// Keep clusters together. Short words favor a vowel over an entire sequence
// of one-frame mouth changes. An isolated consonant may still close the lips.
const common = new Map(Object.entries({
  i:[4,5], my:[3,4,5], me:[3,5], you:[7], your:[7,6], to:[7], two:[7],
  the:[9,10], of:[10,8], a:[4], one:[7,4], are:[4], here:[5,10],
  is:[5,10], was:[7,4], come:[4,3], lose:[9,7,10], do:[7], no:[6],
  for:[8,6], and:[4,10], we:[7,5], with:[7,5,9], 'i’m':[4,3]
}))
const letters = {
  m:3,b:3,p:3, a:4,ah:4,ai:5,ay:5,au:6,aw:6,
  e:5,ea:5,ee:5,ey:5,i:5,y:5, oa:6,o:6,ow:6,oi:6,oy:6,
  u:7,oo:7,ou:7,ue:7,ew:7,w:7, f:8,v:8,ph:8, l:9,th:9
}
function spelling(word, slots) {
  const key=word.toLowerCase().replace(/['’]/g,'’').replace(/[^a-z’]/g,'')
  const chunks=key.replace(/([^aeiou])e$/,'$1').match(/ah|ai|ay|au|aw|ea|ee|ey|oa|ow|oi|oy|oo|ou|ue|ew|ph|th|[a-z]/g)
  const full=common.get(key) ?? chunks?.map(c=>letters[c]??10) ?? [/\p{L}|\p{N}/u.test(word)?10:3]
  const shapes=full.filter((s,i)=>s!==full[i-1])
  if (shapes.length<=slots) return shapes
  const strong=shapes.filter(s=>s!==10)
  if (strong.length<=slots) return strong
  if (slots===1) return [strong.find(s=>s>=4&&s<=7) ?? strong[0]]
  // Keep a leading closure and distribute remaining samples over the word.
  const result=Array.from({length:slots},(_,i)=>strong[Math.floor(i*strong.length/slots)])
  if (!result.some(s=>s>=4&&s<=7)) result[1]=strong.find(s=>s>=4&&s<=7) ?? result[1]
  return result
}

function validate(rows,field) {
  if (!Array.isArray(rows)) throw TypeError('Expected aligned '+field+' rows')
  let last=0
  for (const row of rows) {
    if (typeof row?.[field]!=='string'||!row[field].trim()||!Number.isFinite(row.start)||
      !Number.isFinite(row.end)||row.start<last-1e-7||row.start<0||row.end<=row.start)
      throw RangeError('Invalid or overlapping '+field+' interval')
    last=row.end
  }
  return last
}

function gate(states,samples,rate,fps) {
  const levels=new Float32Array(states.length)
  let peak=0
  for (let i=0;i<states.length;i++) {
    const a=Math.floor(i*rate/fps), b=Math.min(samples.length,Math.floor((i+1)*rate/fps))
    let sum=0
    for (let j=a;j<b;j++) sum+=samples[j]*samples[j]
    levels[i]=b>a?Math.sqrt(sum/(b-a)):0
    peak=Math.max(peak,levels[i])
  }
  // Ignore brief dropouts between phonemes. Use the dry voice, never a mixed bed.
  const threshold=Math.max(.0005,peak*.018)
  for (let i=0;i<levels.length;) {
    if (levels[i]>=threshold) {i++;continue}
    let end=i+1
    while (end<levels.length&&levels[end]<threshold) end++
    if (!i||end===levels.length||end-i>=Math.max(2,Math.round(fps*.065))) states.fill(3,i,end)
    i=end
  }
}

// Times are seconds from firstFrame. The visible interval ends at endFrame
// inclusive. A trimmed line stays in its active shape through a mid-word cut.
export function speechCues(words,{fps=24,firstFrame=1,endFrame,phones=[],samples,sampleRate}={}) {
  if (!Number.isFinite(fps)||fps<=0||!Number.isSafeInteger(firstFrame)||firstFrame<0||
      (endFrame!==undefined&&(!Number.isSafeInteger(endFrame)||endFrame<firstFrame)))
    throw RangeError('Invalid speech frame range')
  if (samples!==undefined&&(!(samples instanceof Float32Array)||!Number.isFinite(sampleRate)||
      sampleRate<fps||!samples.every(Number.isFinite))) throw TypeError('Expected finite mono Float32 PCM and sampleRate')
  const duration=Math.max(validate(words,'word'),validate(phones,'phone'))
  const start=t=>Math.floor(t*fps+1e-8), end=t=>Math.ceil(t*fps-1e-8)
  const last=Math.min(end(duration),endFrame===undefined?Infinity:endFrame-firstFrame)
  if (!Number.isSafeInteger(firstFrame+last)||last>10000000) throw RangeError('Speech timeline too long')
  const states=new Uint8Array(last+1).fill(3)
  const minHold=Math.max(2,Math.round(.06*fps))
  for (const [index,row] of words.entries()) {
    // The next onset owns any shared frame. Budget the poses after rounding.
    const next=index+1<words.length ? start(words[index+1].start) : Infinity
    const a=start(row.start), n=Math.max(1,Math.min(end(row.end),next)-a)
    if(a>last) break
    const shapes=spelling(row.word,Math.max(1,Math.floor(n/minHold)))
    for (let j=0;j<n&&a+j<=last;j++) states[a+j]=shapes[Math.floor(j*shapes.length/n)]
  }
  if (samples!==undefined) gate(states,samples,sampleRate,fps)
  for (const row of phones) states.fill(phoneShape(row.phone),start(row.start),end(row.end))
  const changes=[]
  for (let i=0;i<states.length;i++)
    if (states[i]!==states[i-1]) changes.push({frame:firstFrame+i,mouth:states[i]})
  return changes
}
