// Select by exact catalog ID. Keep the Three.js selector and all of its PNG dependencies together.
import {lstatSync, mkdirSync, readFileSync, realpathSync, writeFileSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';
import {parseArgs} from 'node:util';

const usage = 'face_library.mjs list [words...] | stage NEW_FOLDER popular/ID ... [--library DIRECTORY]';

function stage(root, pack, index, [folder, ...ids]) {
    if (!folder || !ids.length) throw Error(usage);
    const faces = [...new Set(ids)].map(id => {
        if (!index.has(id)) throw Error(`Unknown face ID: ${id}`);
        return index.get(id);
    });
    if (!pack.overlays?.freckles || !pack.overlays.speech) throw Error('Missing face overlays');
    const images = new Set([...faces.map(face => face.file), ...Object.values(pack.overlays)]);
    if (!lstatSync(join(root, 'png')).isDirectory()) throw Error('Expected a local png directory');

    // Read every input before creating the destination, including files shared by several faces.
    const files = new Map([
        ['popular-faces.json', JSON.stringify({...pack, faces}, null, 2) + '\n'],
        ['popular-faces.mjs', readSource(root, 'popular-faces.mjs')],
    ]);
    for (const file of images) {
        if (typeof file !== 'string' || !/^png\/[\w-][\w .'-]*\.png$/.test(file))
            throw Error(`Unsafe PNG path: ${file}`);
        files.set(file, readSource(root, file));
    }

    const dest = resolve(folder);
    mkdirSync(dirname(dest), {recursive:true});
    mkdirSync(dest); // Refuse an existing file, directory or symlink.
    mkdirSync(join(dest, 'png'));
    for (const [file, bytes] of files) writeFileSync(join(dest, file), bytes, {flag:'wx'});
    console.log(`Staged ${faces.length} faces and ${images.size} PNGs in ${dest}`);
}

function readSource(root, file) {
    const path = join(root, file);
    if (!lstatSync(path).isFile()) throw Error(`Expected a regular file: ${path}`);
    return readFileSync(path);
}

function main() {
    const {positionals, values} = parseArgs({allowPositionals:true,
        options:{library:{type:'string'}, help:{type:'boolean'}}});
    if (values.help) return console.log(usage);
    const [action, ...args] = positionals;
    if (!['list','stage'].includes(action)) throw Error(usage);
    const root = realpathSync(values.library ?? 'Roblox Second Brain/raw/models/Kreelux/Character Faces');
    const pack = JSON.parse(readSource(root, 'popular-faces.json'));
    const index = new Map();
    for (const face of pack.faces) {
        if (!face.id?.startsWith('popular/') || index.has(face.id))
            throw Error(`Invalid or duplicate face ID: ${face.id}`);
        index.set(face.id, face);
    }
    if (action === 'stage') return stage(root, pack, index, args);

    const words = args.join(' ').toLowerCase().split(/\s+/).filter(Boolean);
    const rows = pack.faces.map(({id,name,category,emotion,use}) =>
        [id,name,category,emotion,use].filter(Boolean).join(' | '));
    const matches = rows.filter(row => words.every(word => row.toLowerCase().includes(word)));
    console.log(matches.join('\n') || 'No matching faces.');
}

try {
    main();
} catch (error) {
    console.error(error.message);
    process.exitCode = 1;
}
