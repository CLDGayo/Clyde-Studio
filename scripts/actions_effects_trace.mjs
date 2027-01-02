// Index the original effect data without evaluating MoLang or substituting
// the converter's sprite previews for the pack's particle simulation.
export function traceEffects({resources, catalog, active, raw}) {
  const files = new Set(resources.files.map(f => f.path))
  const models = new Map(catalog.models.map(m => [m.id, m]))
  const parse = path => JSON.parse(raw(path).toString('utf8').replace(/^\uFEFF/, ''))
  function resolve(profile, path) {
    const override = 'subpacks/' + profile + '/' + path
    return files.has(override) ? override : files.has(path) ? path : null
  }
  function textures(profiles, key) {
    // Match the converter's pack.texture lookup, including case and precedence.
    return Object.fromEntries(profiles.map(p => [p,
      resolve(p, key + '.png') ?? resolve(p, key + '.tga') ?? resolve(p, key)]))
  }

  const particles = resources.effects.map(({id, source, texture, model}) => {
    const effect = parse(source).particle_effect
    const {description, components} = effect
    if (description.identifier !== id || description.basic_render_parameters.texture !== texture)
      throw Error('Particle source mismatch: ' + source)
    const profiles = active(source)
    const row = {id, source, profiles, texture, textures: textures(profiles, texture)}
    const uv = components['minecraft:particle_appearance_billboard']?.uv
    if (uv?.flipbook) row.flipbook = uv.flipbook
    for (const kind of ['emitter', 'particle']) {
      const events = components['minecraft:' + kind + '_lifetime_events']
      if (events) row[kind + 'LifetimeEvents'] = events
    }
    if (effect.events) row.events = Object.keys(effect.events)
    if (effect.curves) row.curves = Object.keys(effect.curves)
    if (model) {
      const m = models.get(model)
      if (m?.source !== source || !profiles.includes(m.profile))
        throw Error('Particle model mismatch: ' + model)
      row.glb = {model, file: m.file, profile: m.profile}
    }
    return row
  })

  // Keep the GLB playback schedules distinct from the atlas rows. A texture
  // can serve multiple tiles or variants, and some item atlases have no row.
  const animatedModels = catalog.models.filter(m => m.flipbook).map(m => ({
    model: m.id, file: m.file, profile: m.profile, source: m.source,
    texturePaths: m.texturePaths, flipbook: m.flipbook
  }))
  const flipbooks = []
  for (const source of files) {
    if (!/^(?:subpacks\/[^/]+\/)?textures\/flipbook_textures\.json$/.test(source)) continue
    const profiles = active(source)
    for (const [index, entry] of parse(source).entries()) {
      const texture = entry.flipbook_texture
      const paths = textures(profiles, texture)
      const textureModels = animatedModels.filter(m => m.texturePaths.includes(paths[m.profile]))
      flipbooks.push({source, index, profiles, texture, textures: paths, entry,
        textureModels: textureModels.map(m => m.model)})
    }
  }
  const counts = {
    particles: particles.length, particleIds: new Set(particles.map(p => p.id)).size,
    particleFlipbooks: particles.filter(p => p.flipbook).length,
    particleModels: particles.filter(p => p.glb).length,
    flipbooks: flipbooks.length, flipbookTextures: new Set(flipbooks.map(f => f.texture)).size,
    animatedModels: animatedModels.length
  }
  return {particles, flipbooks, animatedModels, counts}
}
