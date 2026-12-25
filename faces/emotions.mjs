// What each feeling does to the whole face. Only the changes from rest are listed.
// L and R are the picture's left and right. "both" sets the two sides together.
import { rest } from './shapes.mjs'
const E = (both, L = {}, R = {}) => ({ eyeL: { ...both, ...L }, eyeR: { ...both, ...R } })
const B = (both, L = {}, R = {}) => ({ browL: { ...both, ...L }, browR: { ...both, ...R } })
export const emotions = {
  neutral: { mouth: { w: .24, smile: .12 } },
  happy: { ...E({ low: .1 }), ...B({ up: .035, bend: .55 }), mouth: { w: .34, smile: .62, dimple: .7 } },
  delighted: { ...E({ wide: 1.12 }), ...B({ up: .1, bend: .8 }), mouth: { w: .36, h: .125, share: .12, round: .35, smile: .42, teeth: .3, tongue: .34, dimple: 1 } },
  laughing: { ...E({ open: 0, arc: 1.15 }), ...B({ up: .08, bend: .9 }), mouth: { w: .38, h: .15, share: .1, round: .3, smile: .45, teeth: .27, tongue: .4, dimple: 1 } },
  grin: { ...E({ low: .2 }), ...B({ up: .04, bend: .5 }), mouth: { w: .37, h: .075, share: .4, round: .15, smile: .42, teeth: .46, low: .46, dimple: 1 } },
  smug: { ...E({ open: .56, low: .08 }), ...B({ up: -.005, bend: .15 }, {}, { up: .085, bend: .7 }), mouth: { x: .05, w: .27, smile: .42, tilt: .2, dimple: .4 } },
  // a smile that is not true: teeth held too wide, brows pinched up in the middle
  bluffing: { ...E({ wide: 1.05, low: .1 }), ...B({ up: .05, tilt: .5, bend: .1, in: .02 }), mouth: { w: .35, h: .062, share: .5, round: .1, smile: .12, teeth: .46, low: .46, dimple: .8 } },
  hopeful: { ...E({ wide: 1.14 }), ...B({ up: .095, tilt: .34, bend: .5 }), mouth: { w: .25, smile: .42 } },
  relieved: { ...E({ open: 0, arc: -1 }), ...B({ up: .03, tilt: .25, bend: .55 }), mouth: { w: .32, smile: .6, dimple: .6 } },
  worried: { ...E({ wide: 1.06 }), ...B({ up: .045, tilt: .62, bend: -.05, in: .02 }), mouth: { w: .2, smile: -.34, tilt: .06 } },
  sad: { ...E({ open: .72, lid: -.32 }), ...B({ up: .02, tilt: .72, bend: -.1, in: .015 }), mouth: { w: .2, smile: -.55 } },
  ashamed: { ...E({ open: .5, lid: -.3 }), ...B({ up: -.02, tilt: .7, bend: -.05, in: .02 }), gaze: { x: -.03, y: -.05 }, mouth: { x: -.02, w: .15, smile: -.3 } },
  angry: { ...E({ open: .7, lid: .55, low: .1 }), ...B({ up: -.085, tilt: -.62, bend: -.1, in: .035 }), furrow: 1, mouth: { w: .26, smile: -.5, tilt: .08, ink: 1.15 } },
  determined: { ...E({ open: .86, lid: .16 }), ...B({ up: -.035, tilt: -.26, bend: .2, in: .01 }), mouth: { w: .25, smile: .2, tilt: .08 } },
  scared: { ...E({ wide: 1.3 }), ...B({ up: .12, tilt: .55, bend: .15, in: .02 }), mouth: { w: .27, h: .07, share: .55, round: .3, smile: -.3, teeth: .45, low: .45 } },
  surprised: { ...E({ wide: 1.28 }), ...B({ up: .13, bend: .8 }), mouth: { w: .085, h: .1, share: .5, round: 1, smile: 0 } },
  curious: { ...E({ wide: 1.05 }), ...B({ up: 0, bend: .25 }, {}, { up: .1, bend: .75 }), mouth: { x: .03, w: .14, smile: .1, tilt: .1 } },
  deadpan: { ...E({ open: .52 }), ...B({ up: -.03, bend: 0 }), mouth: { w: .2, smile: 0 } },
  disgusted: { ...E({ open: .6, low: .22 }, { low: .34 }), ...B({ up: -.05, tilt: -.3, in: .02 }, {}, { up: .04, tilt: 0 }), furrow: .6, mouth: { x: -.03, w: .22, smile: -.4, tilt: -.28 } },
  wince: { eyeL: { pinch: 1, open: 0 }, eyeR: { open: .5, low: .2, lid: .3 }, ...B({ up: -.06, tilt: -.3, in: .02 }), furrow: .6, mouth: { x: -.03, w: .3, h: .055, share: .45, round: .1, smile: .02, tilt: -.1, teeth: .46, low: .46 } },
  wink: { eyeL: { open: 0, arc: 1.1 }, eyeR: { wide: 1.06 }, ...B({ up: .03, bend: .6 }, { up: -.02 }, { up: .1 }), mouth: { x: .04, w: .31, smile: .5, tilt: .14, dimple: .7 } }
}
// Eight mouth shapes for speech. smile, tilt and lean come from the feeling, so the same word looks different when he is sad.
export const speech = {
  3: { w: .24, h: 0, ink: 1.05 },                                                     // M B P, pauses
  4: { w: .29, h: .165, share: .26, round: .5, teeth: .2, tongue: .26 },              // AH
  5: { w: .36, h: .09, share: .34, round: .2, teeth: .42, low: .16, tongue: .26 },    // EE
  6: { w: .17, h: .15, share: .44, round: 1, teeth: .1, tongue: .2 },                 // OH
  7: { w: .09, h: .078, share: .5, round: 1 },                                        // OO, W
  8: { w: .27, h: .055, share: .5, round: .25, teeth: .7 },                           // F V
  9: { w: .27, h: .105, share: .34, round: .4, teeth: .25, tongue: .6 },              // L TH
  10: { w: .27, h: .062, share: .4, round: .3, teeth: .46, low: .1, tongue: .26 }     // other consonants
}
// How far the mouth opens and how wide it goes when he talks in each feeling. bite shows the lower teeth as well.
export const voice = {
  delighted: { h: 1.15, w: 1.12 }, laughing: { h: 1.2, w: 1.15 }, happy: { w: 1.1 }, grin: { w: 1.12, bite: .12 }, surprised: { h: 1.2, w: .92 },
  angry: { h: 1.08, w: 1.12, bite: .2 }, scared: { h: 1.05, bite: .16 }, bluffing: { w: 1.12, bite: .16 }, determined: { w: 1.04, bite: .1 }, disgusted: { bite: .14 },
  smug: { h: .82, w: .95 }, sad: { h: .72, w: .86 }, ashamed: { h: .62, w: .8 }, worried: { h: .88, w: .9 }, deadpan: { h: .6, w: .9 }, relieved: { h: .9 }, wince: { bite: .2 }
}
export function pose(name, amount = 1, base = rest) {
  if (!emotions[name]) throw Error('Unknown feeling ' + name + '. Use ' + Object.keys(emotions).join(', '))
  return blend(base, emotions[name], amount)
}
// Move every listed number toward the change by the given amount.
export function blend(base, change, k = 1) {
  if (typeof base === 'number') return change === undefined ? base : base + (change - base) * k
  return Object.fromEntries(Object.entries(base).map(([key, v]) => [key, blend(v, change?.[key], k)]))
}
