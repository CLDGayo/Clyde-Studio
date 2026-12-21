// Cubic Hermite path in seconds, retaining exact entrance, exit and beat poses.
// Keys are [seconds, eyeXYZ, aimXYZ, verticalDegrees, rollRadians] as flat numbers.
export function path(keys){
 if(keys.length<2||keys.some((a,i)=>a.length<8||!a.every(Number.isFinite)||(i>0&&a[0]<=keys[i-1][0])||a[7]<5||a[7]>160))throw Error('Invalid camera keys');
 return t=>{
  if(!Number.isFinite(t))throw TypeError('Non-finite time');
  let i=0;while(i<keys.length-2&&keys[i+1][0]<t)i++;
  const a=keys[i],b=keys[i+1],p=keys[i-1]||a,n=keys[i+2]||b,h=b[0]-a[0],s=Math.min(1,Math.max(0,(t-a[0])/h));
  const array=Array.from({length:8},(_,j)=>{
   const k=j+1,av=a[k]??0,bv=b[k]??0;
   const slope=(left,right)=>left*right<=0?0:2*left*right/(left+right);
   const mid=(bv-av)/h,ma=p===a?mid:slope((av-(p[k]??0))/(a[0]-p[0]),mid),mb=n===b?mid:slope(mid,((n[k]??0)-bv)/(n[0]-b[0]));
   return av+(bv-av)*s*s*(3-2*s)+h*s*(1-s)*(ma*(1-s)-mb*s);
  });
  return [array.slice(0,3),array.slice(3,6),array[6],array[7]];
 };
}
