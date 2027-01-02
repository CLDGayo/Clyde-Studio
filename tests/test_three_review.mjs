// Run with node tests/test_three_review.mjs /path/to/take-folder (three + playwright installed).
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, symlinkSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

// A fresh KREELUX_TEST_DIR retains the validated fixture for test_three_handoff.py.
const keep = process.env.KREELUX_TEST_DIR;
const root = keep ? resolve(keep) : mkdtempSync(join(tmpdir(), 'kreelux-review-'));
if (keep) mkdirSync(root);
const script = fileURLToPath(new URL('../scripts/three_review.mjs',import.meta.url));
const take = {
    title:'Café </script> & Friends', fps:24, width:1920, height:1080, start:1, end:8,
    glb:'test.glb', controls:['Rig'], shots:[{id:'S01',start:1,end:3,camera:'Main Camera'}, {id:'S02',start:4,end:8,camera:'Second Camera'}],
    marks:[{frame:4,label:'</script><script>throw 1</script>'}]
};

function fixture(animated=true, fault, change=()=>{}) {
    // One fixed triangle and two cameras mounted on the same animated parent.
    let binary = Buffer.from(new Float32Array([
        0, 7/24, -.75,0,0, .75,0,0, -.36,-.7,-3, .36,-.7,-3, 0,.7,-3
    ]).buffer);
    const data = {
        asset:{version:'2.0'}, scene:0, scenes:[{nodes:[0,3]}],
        nodes:[{name:'Rig', children:[1,2]}, {name:'Main Camera',camera:0},
               {name:'Second Camera',camera:0,translation:[-.75,0,0]}, {mesh:0}],
        cameras:[{type:'perspective', perspective:{yfov:1,znear:.1,zfar:50}}],
        meshes:[{primitives:[{attributes:{POSITION:2},material:0}]}],
        extensionsUsed:['KHR_materials_unlit'],
        materials:[{extensions:{KHR_materials_unlit:{}},pbrMetallicRoughness:{baseColorFactor:[1,0,0,1]}}],
        buffers:[{byteLength:binary.length}],
        bufferViews:[[0,8],[8,24],[32,36]].map(([byteOffset,byteLength])=>({buffer:0,byteOffset,byteLength})),
        accessors:[
            {bufferView:0,componentType:5126,count:2,type:'SCALAR',min:[0],max:[7/24]},
            {bufferView:1,componentType:5126,count:2,type:'VEC3'},
            {bufferView:2,componentType:5126,count:3,type:'VEC3',min:[-.36,-.7,-3],max:[.36,.7,-3]}
        ],
        animations:[{channels:[{sampler:0,target:{node:0,path:'translation'}}],
                     samplers:[{input:0,output:1,interpolation:'LINEAR'}]}]
    };
    if (!animated) {
        delete data.animations;
        data.extensionsUsed.push('KHR_lights_punctual');
        data.extensions={KHR_lights_punctual:{lights:[{type:'directional'},{type:'spot'},{type:'point'}]}};
        for (const [light,name] of ['Winter Sun','Spot','Point'].entries()) {
            data.scenes[0].nodes.push(data.nodes.length);
            data.nodes.push({name,extensions:{KHR_lights_punctual:{light}}});
        }
    }
    if (fault) {
        // Each of these once stopped the Blender import only after a full capture.
        const extra = {normal:[NaN,0,1, 0,0,1, 0,0,1], turn:[0,0,.9,0, 0,0,.9,0], lamp:[1,1,1, 0,0,0]}[fault];
        data.bufferViews.push({buffer:0,byteOffset:binary.length,byteLength:4*extra.length});
        data.accessors.push({bufferView:3,componentType:5126,count:fault==='normal'?3:2,type:fault==='turn'?'VEC4':'VEC3'});
        if (fault==='normal') data.meshes[0].primitives[0].attributes.NORMAL=3;
        else {
            const node = fault==='turn' ? 0 : data.nodes.push({name:'Lamp'})-1;
            if (fault==='lamp') data.nodes[0].children.push(node);
            data.animations[0].channels.push({sampler:1,target:{node,path:fault==='turn'?'rotation':'scale'}});
            data.animations[0].samplers.push({input:0,output:3,interpolation:'STEP'});
        }
        binary = Buffer.concat([binary,Buffer.from(new Float32Array(extra).buffer)]);
        data.buffers[0].byteLength = binary.length;
    }
    change(data,binary);
    const json = JSON.stringify(data);
    const header = Buffer.from(json.padEnd(Math.ceil(json.length / 4) * 4));
    const ints = (...v)=>Buffer.from(new Uint32Array(v).buffer);
    return Buffer.concat([ints(0x46546c67,2,28+header.length+binary.length,header.length,0x4e4f534a),
                          header,ints(binary.length,0x004e4942),binary]);
}

function run(changes, ...args) {
    writeFileSync(join(root,'take.json'),JSON.stringify({...take,...changes}));
    return spawnSync(process.execPath,[script,'take.json','review.html', ...args],{cwd:root,encoding:'utf8'});
}
try {
    symlinkSync(resolve(process.argv[2] || '.', 'node_modules'),join(root,'node_modules'),'dir');
    writeFileSync(join(root,'test.glb'),fixture());
    const [a,b] = take.shots;
    assert.match(run({},'--native').stderr,/--native requires --frames/);
    assert.match(run({},'--design','--native','--frames','still').stderr,/design/);
    for (const profile of ['continuous','long']) {
        const move = run({profile});
        assert.equal(move.status,0,move.stderr);
        rmSync(join(root,'review.html'));
        assert.match(run({profile,shots:[a,{...b,cameraMode:'insert'}]}).stderr,/continuous path/i);
    }
    // An animated parent must actually carry the camera during its assigned shot.
    writeFileSync(join(root,'scale.glb'),fixture(true,undefined,d=>{
        d.animations[0].channels[0].target.path='scale';
    }));
    assert.match(run({profile:'continuous',glb:'scale.glb'}).stderr,/continuous path/i);
    writeFileSync(join(root,'late.glb'),fixture(true,undefined,d=>{
        // Discrete camera jump on the very last frame, with no movement in S01.
        d.animations[0].samplers[0].interpolation='STEP';
    }));
    assert.match(run({profile:'continuous',glb:'late.glb'}).stderr,/S01 on the continuous path/i);
    // A Float32 endpoint at 2882/24 rounds up by more than a microsecond.
    // The previous move must not leak across the cut into a held final frame.
    writeFileSync(join(root,'boundary.glb'),fixture(true,undefined,(d,bytes)=>{
        bytes.writeFloatLE(2882/24,4);
        d.accessors[0].max=[Math.fround(2882/24)];
    }));
    assert.match(run({profile:'continuous',glb:'boundary.glb',end:2883,
        shots:[{...a,end:2882},{...b,start:2883,end:2883}]}).stderr,/S02 on the continuous path/i);
    for(const [edit,error] of [
        [{fps:23.98}, /fps/],
        [{width:1082}, /raster/],
        [{end:1}, /range/],
        [{shots:[a,{...b,start:5}]}, /contiguous/],
        [{shots:[a,{...b,start:3}]}, /contiguous/],
        [{shots:[a,{...b,camera:'Absent'}]}, /camera/i],
        [{end:9,shots:[a,{...b,end:9}]}, /duration/i],
        [{marks:[{frame:9,label:'Past end'}]}, /mark/i],
        [{shots:[{...a,locked:true},b]}, /stands still/],
        [{shots:[{...a,locked:'yes'},b]}, /true or false/],
        [{shots:[{...a,focus:[[1,2,.05],[9,2,.05]]},b]}, /focus rows/],
        [{shots:[{...a,focus:[[1,0,.05]]},b]}, /focus rows/]
    ]) assert.match(run(edit).stderr,error);
    for (const [fault,error] of [['normal',/Not a number/],['turn',/unit length on Rig/],['lamp',/controls: Lamp/]]) {
        writeFileSync(join(root,'fault.glb'),fixture(true,fault));
        assert.match(run({glb:'fault.glb'}).stderr,error);
    }
    // A still camera passes only when the plan says it stands still.
    writeFileSync(join(root,'still.glb'),fixture(true,undefined,d=>{d.nodes[0].children=[1];d.scenes[0].nodes.push(2)}));
    assert.match(run({glb:'still.glb'}).stderr,/Unanimated camera for S02/);
    assert.match(run({profile:'continuous',glb:'still.glb',shots:[a,{...b,locked:true}]}).stderr,/continuous path/i);
    const stands = run({glb:'still.glb',shots:[a,{...b,locked:true,focus:[[4,3,.05]]}]});
    assert.equal(stands.status,0,stands.stderr);
    rmSync(join(root,'review.html'));
    const mixed = run({glb:'still.glb',profile:'hybrid',shots:[
        {...a,end:6,cameraMode:'tracking'},
        {...b,start:7,cameraMode:'insert',reason:'reaction',locked:true,focus:[[7,3,.05]]}
    ]});
    assert.equal(mixed.status,0,mixed.stderr);
    assert.match(mixed.stdout,/"trackingFraction":0.75/);
    rmSync(join(root,'review.html'));
    // A still camera written on every frame has keys that never change. It stands still too.
    writeFileSync(join(root,'still.glb'),fixture(true,undefined,(d,bytes)=>bytes.writeFloatLE(-.75,20)));
    assert.match(run({profile:'continuous',glb:'still.glb'}).stderr,/continuous path/i);
    const held = run({glb:'still.glb',shots:[a,b].map(s=>({...s,locked:true}))});
    assert.equal(held.status,0,held.stderr);
    rmSync(join(root,'review.html'));
    const known = run({glb:'fault.glb',controls:['Rig','Lamp']});
    assert.equal(known.status,0,known.stderr);
    rmSync(join(root,'review.html'));
    writeFileSync(join(root,'static.glb'),fixture(false));
    const design = {glb:'static.glb',width:640,height:360,marks:[{frame:6,label:'Detail'}]};
    assert.match(run(design).stderr,/clip/);
    assert.match(run(design,'--views','views').stderr,/design/);
    assert.match(run(design,'--design','--frames','frames').stderr,/design/);
    assert.match(run(design,'--design','--reference','world.ndjson').stderr,/design/);
    assert.match(run({...design,shots:[a,{...b,camera:'Absent'}]},'--design').stderr,/camera/i);
    const single = run({...design,end:1,shots:[{...a,end:1}],marks:[]},'--design');
    assert.equal(single.status,0,single.stderr);
    rmSync(join(root,'review.html'));
    const lighting={shadowKeys:['Winter Sun','Spot'],shadowSpan:12};
    for (const edit of [{shadowKeys:['Point']},{shadowKeys:['Missing']},{shadowKeys:['Rig']},
                        {shadowKeys:['Spot','Spot']},{shadowSpan:0}]) {
        assert.match(run({...design,...edit},'--design').stderr,/shadow/i);
    }
    const stills = run({...design,...lighting},'--design','--views','views');
    assert.equal(stills.status,0,stills.stderr);
    const stillNames = readdirSync(join(root,'views')).sort();
    assert.deepEqual(stillNames,['000001.png','000004.png','000006.png','views.json']);
    const receipt=JSON.parse(readFileSync(join(root,'views','views.json')));
    assert.equal(receipt.authored_lights,true);
    assert.deepEqual(receipt.shadowKeys,lighting.shadowKeys);
    assert.equal(receipt.shadowSpan,lighting.shadowSpan);
    assert.deepEqual(receipt.views.map(v=>v.camera),[a.camera,b.camera,b.camera]);
    assert.notEqual(receipt.views[0].sha256,receipt.views[1].sha256);
    assert.equal(receipt.views[1].sha256,receipt.views[2].sha256);
    const image=readFileSync(join(root,'views','000004.png'));
    assert.deepEqual([image.readUInt32BE(16),image.readUInt32BE(20)],[640,360]);
    rmSync(join(root,'review.html'));
    const camera = run({...design,glb:'test.glb'},'--design','--views','camera');
    assert.equal(camera.status,0,camera.stderr);
    const moving=JSON.parse(readFileSync(join(root,'camera','views.json')));
    assert.notEqual(moving.views[1].sha256,moving.views[2].sha256);
    rmSync(join(root,'review.html'));
    // Blender refused a preview lamp 19 km away only after the whole capture.
    writeFileSync(join(root,'fault.glb'),fixture(true,undefined,
        d=>d.scenes[0].nodes.push(d.nodes.push({name:'Part',translation:[19000,0,0]})-1)));
    assert.match(run({glb:'fault.glb',controls:['Rig','Part']},'--frames','stopped','--reference','stopped.ndjson').stderr,
        /Part is over 2 km from the origin at frame 1/);
    assert(!readdirSync(root).includes('stopped'),'pictures were taken before the motion check');
    for (const name of ['review.html','stopped.ndjson']) rmSync(join(root,name));
    const focus = [[1,2,.012],[3,3,.008]];
    const full = run({shots:[{...a,focus},b]},'--frames','native','--native');
    assert.equal(full.status,0,full.stderr);
    const html = readFileSync(join(root,'review.html'),'utf8');
    const cuts = JSON.parse(html.match(/const cuts = (.+);/)[1]);
    assert.deepEqual(cuts.map(cut=>cut.focus),[focus,undefined]);
    const native = JSON.parse(readFileSync(join(root,'native','capture.json')));
    assert.deepEqual(native.raster,[take.width,take.height]);
    assert.equal(Object.keys(native.frames).length,8);
    for (const file of Object.keys(native.frames)) {
        const png = readFileSync(join(root,'native',file));
        assert.deepEqual([png.readUInt32BE(16),png.readUInt32BE(20)],[take.width,take.height]);
    }
    rmSync(join(root,'review.html'));
    assert.match(run({},'--native','--frames','native').stderr,/fresh, distinct/);
    const valid = run({},'--frames','frames','--reference','world.ndjson');
    assert.equal(valid.status,0,valid.stderr);
    assert.doesNotMatch(readFileSync(join(root,'review.html'),'utf8'), /<script>throw 1/);
    const names = readdirSync(join(root,'frames')).filter(n=>n.endsWith('.png')).sort();
    assert.deepEqual(names,Array.from({length:8},(_,i)=>'00000'+(i+1)+'.png'));
    const [header,...rows]=readFileSync(join(root,'world.ndjson'),'utf8').trim().split('\n').map(line=>JSON.parse(line));
    assert.deepEqual(header.names,['Rig','Main Camera','Second Camera']);
    assert.deepEqual(rows.map(row=>row.camera),take.shots.flatMap(s=>Array(s.end-s.start+1).fill(s.camera)));
    const capture=JSON.parse(readFileSync(join(root,'frames','capture.json')));
    assert.deepEqual(Object.keys(capture.frames),names);
    const sha = bytes=>createHash('sha256').update(bytes).digest('hex');
    assert.equal(capture.take_sha256,sha(readFileSync(join(root,'take.json'))));
    assert.equal(capture.glb_sha256,sha(readFileSync(join(root,take.glb))));
    const images=names.map(n=>readFileSync(join(root,'frames',n)));
    for(const png of images) assert.deepEqual([png.readUInt32BE(16),png.readUInt32BE(20)],[480,270]);
    assert.deepEqual(Object.values(capture.frames),images.map(sha));
    assert.equal(new Set(images.map(sha)).size,8);
    assert.notEqual(run({}).status,0);
    if(!keep) rmSync(join(root,'review.html'));
    assert.notEqual(run({},'--frames','frames').status,0);
    console.log('PASS: import and distance faults named before capture, static and animated design views, clip, focus routes, unsafe text, frame range, quarter and native captures, overwrite guards');
} finally {
    if(!keep) rmSync(root,{force:true,recursive:true});
}
