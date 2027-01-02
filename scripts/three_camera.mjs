// Is the shot camera ever inside a solid thing? The same question as CAMERA_INSIDE_BODY in the Blender audit: a mesh
// holds the camera when every way out of it goes through the back of its surface. Used by three_review.mjs --camera.
// ponytail: an open shape (a hill without a bottom, a sheet) has a way out, so only the reviewer can see that one.
import {writeFileSync} from 'node:fs';

export async function saveCamera(page, {start, end, shots, hashes}, file) {
    await page.evaluate(async ()=>{
        const T = await import('three'), review = window.kreeluxReview;
        const probe = new T.MeshBasicMaterial({side:T.DoubleSide}), caster = new T.Raycaster();
        // Down first: open ground answers at once. Crooked, so that no ray runs along an edge of a block.
        const ways = [[.03,-1,.05],[.04,1,-.03],[1,.05,.03],[-1,.03,-.04],[.05,-.03,1],[-.03,.04,-1]].map(w=>new T.Vector3(...w).normalize());
        const eye = new T.Vector3(), here = new T.Vector3(), way = new T.Vector3(), back = new T.Matrix4(), one = new T.Matrix4();
        // A sky is drawn from its inside on purpose, and a camera may fly through light.
        const seen = m=>m.visible!==false && m.colorWrite!==false && m.opacity>0 && m.side!==T.BackSide &&
            m.blending!==T.AdditiveBlending && !(m.isShaderMaterial && m.transparent && !m.depthWrite);
        // Three.js keeps the first bounds of a thing whose points move later, and draws by them. Measure, then put back.
        const measured = (mesh,use)=>{
            const kept = [...new Set([mesh,mesh.geometry])].filter(o=>'boundingBox' in o).map(o=>[o,o.boundingBox,o.boundingSphere]);
            for (const [o] of kept) o.boundingBox = o.boundingSphere = null;
            try { return use(kept[0][0]); }
            finally { for (const [o,box,sphere] of kept) Object.assign(o,{boundingBox:box,boundingSphere:sphere}); }
        };
        const boxes = new WeakMap();
        const boxOf = mesh=>{
            const points = mesh.geometry.attributes.position, last = boxes.get(mesh);
            const now = [mesh.geometry.uuid,(points.data ?? points).version,mesh.instanceMatrix?.version].join();
            if (last?.now===now && !mesh.isSkinnedMesh && !mesh.morphTargetInfluences) return last.box;
            const box = measured(mesh,own=>{ own.computeBoundingBox(); return own.boundingBox; });
            boxes.set(mesh,{now,box});
            return box;
        };
        window.kreeluxInside = index=>{
            const camera = review.sample(index), inside = [];
            let world = review.scene;
            while (world.parent) world = world.parent;
            world.updateMatrixWorld(true);
            camera.updateWorldMatrix(true,false);
            eye.setFromMatrixPosition(camera.matrixWorld);
            caster.layers.mask = camera.layers.mask;
            world.traverseVisible(mesh=>{
                if (!mesh.isMesh || !mesh.layers.test(camera.layers) || ![].concat(mesh.material).some(seen)) return;
                if (!boxOf(mesh).containsPoint(here.copy(eye).applyMatrix4(back.copy(mesh.matrixWorld).invert()))) return;
                const look = mesh.material;
                mesh.material = probe;
                const held = measured(mesh,()=>ways.every(w=>{
                    caster.set(eye,w);
                    const hits = caster.intersectObject(mesh,false);
                    // Blocks that touch share a plane, so the back of this one and the front of the next are equally near.
                    return hits.some(hit=>{
                        if (hit.distance>hits[0].distance+1e-4) return false;
                        back.copy(mesh.matrixWorld);
                        if (mesh.isInstancedMesh) { mesh.getMatrixAt(hit.instanceId,one); back.multiply(one); }
                        return way.copy(w).transformDirection(back.invert()).dot(hit.face.normal)>0;
                    });
                }));
                mesh.material = look;
                if (held) inside.push(mesh.name || mesh.parent?.name || 'unnamed');
            });
            return inside;
        };
    });
    const findings = [], open = new Map();
    for (let frame=start;frame<=end;frame++) {
        const shot = shots.find(s=>frame<=s.end).id;
        for (const name of new Set(await page.evaluate(f=>window.kreeluxInside(f),frame))) {
            const last = open.get(name);
            if (last?.shot===shot && last.end===frame-1) { last.end=frame; continue; }
            const row = {shot, code:'CAMERA_INSIDE_BODY', start:frame, end:frame, objects:[name], detail:'the camera is inside it'};
            open.set(name,row);
            findings.push(row);
        }
    }
    writeFileSync(file,JSON.stringify({...hashes, start, end, findings},null,1),{flag:'wx'});
    console.log('Camera inside something:',findings.map(f=>f.shot+' f'+f.start+'-'+f.end+' '+f.objects).join(', ') || 'never');
}
