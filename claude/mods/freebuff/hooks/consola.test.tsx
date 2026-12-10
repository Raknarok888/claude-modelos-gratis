import { expect, mock, test } from 'claude-code/testing'

import { anchoPestana, CONSOLA_PY, duracion, HERRAMIENTA_MCP, PANE_ID, alVolver, vigilarPestana, ventanaAlFinal } from './consola'

/** El envío va aparte (F11) y el módulo del hook no es el que importa la prueba: se le da tiempo a acabar cediendo el turno varias veces. */
const esperarEnvios = async (): Promise<void> => {
  for (let i = 0; i < 25; i++) await new Promise<void>(r => setTimeout(r, 1))
}

// La consola lateral de freebuff (T6). consola.py es de otra tarea: aquí se simula con `process.run`.
const salida = (stdout: string, exitCode = 0) => ({ value: { exitCode, stdout, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } })
const j = (o: unknown): string => `${JSON.stringify(o)}\n`
const CWD = 'C:/proy/copia'
const SESION = 'sesion-abc'

type Llamada = { orden: string; argv: readonly string[] }
type Msg = Record<string, unknown>
type Guion = {
  /** respuesta de `estado` (la conversación guardada) */
  estado?: Msg
  /** `seguir`: una respuesta por llamada; la última se repite */
  seguir?: Msg[]
  /** `enviar` */
  enviar?: Msg
  /** el `estado` que devuelve consola.py después de un `enviar` (cambió la carpeta) */
  estadoTrasEnviar?: Msg
  /** `cd` */
  cd?: Msg
  /** `modelo` */
  modelo?: Msg
  /** `nuevo` */
  nuevo?: Msg
  /** `leer` (texto) */
  leer?: string
  /** lo que contesta `fb.py estado` */
  fb?: string
  /** `enviar` no contesta hasta que se resuelva esto (consola.py lento) */
  retrasoEnviar?: Promise<void>
}

const ESTADO_VACIO = { ok: true, motor: 'freebuff', cwd: CWD, modelo: null, activo: false, mensajes: [] }

/** Todo lo que hay debajo del mod: el motor responde `{ value }` y consola.py responde lo que dice el guion. */
const montar = (on: Parameters<typeof mock.env>[0], g: Guion = {}) => {
  const llamadas: Llamada[] = []
  const registros: Record<string, unknown>[] = []
  const abiertos: Record<string, unknown>[] = []
  const cerrados: string[] = []
  const logs: string[] = []
  const herramientas: Record<string, unknown>[] = []
  let estado: Msg = g.estado ?? ESTADO_VACIO
  let k = 0
  const reloj = mock.clock(on, { now: 10 * 3_600_000 })
  mock.store(on, {})
  mock.env(on, {})
  on('command.register', (_$, e) => {
    registros.push(e as never)

    return { value: { command: e.name } } as never
  })
  on('tool.register', (_$, e) => {
    herramientas.push(e as never)

    return { value: { tool: e.name } } as never
  })
  on('session.cwd', () => ({ value: CWD }) as never)
  on('session.id', () => ({ value: SESION }) as never)
  on('ui.open', (_$, e) => {
    abiertos.push(e as never)

    return { value: { isPlaced: true } }
  })
  on('ui.close', (_$, e) => {
    cerrados.push(e.id)

    return { value: undefined } as never
  })
  on('ui.log', (_$, e) => {
    logs.push(e.text)

    return { value: undefined } as never
  })
  on('ui.status', () => ({ value: undefined }))
  on('ui.notice', () => ({ value: undefined }))
  on('fs.read', () => {
    throw new Error('no existe')
  })
  on('http.fetch', () => {
    throw new Error('sin router')
  })
  on('process.run', async (_$, e) => {
    const i = e.argv.indexOf(CONSOLA_PY)
    if (i < 0) return salida(g.fb ?? '')
    const orden = String(e.argv[i + 1])
    llamadas.push({ orden, argv: e.argv })
    if (orden === 'estado') return salida(j(estado)) as never
    if (orden === 'enviar') {
      if (g.retrasoEnviar) await g.retrasoEnviar
      if (g.estadoTrasEnviar) estado = g.estadoTrasEnviar

      return salida(j(g.enviar ?? { ok: true, trabajo_id: 't1', n: 1 })) as never
    }
    if (orden === 'seguir') {
      const lista = g.seguir ?? [{ trabajo_id: 't1', estado: 'trabajando', progreso: '', desde: 0, terminado: false, archivos_cambiados: [] }]
      const r = lista[Math.min(k, lista.length - 1)]
      k++

      return salida(j(r)) as never
    }
    if (orden === 'leer') return salida(g.leer ?? 'freebuff: sin mensajes en esta conversación.\n') as never

    if (orden === 'nuevo') return salida(j(g.nuevo ?? { ok: true })) as never
    if (orden === 'cd') return salida(j(g.cd ?? { ok: true })) as never
    if (orden === 'modelo') return salida(j(g.modelo ?? { ok: true, modelo: 'x' })) as never

    return salida(j({ ok: true })) as never
  })

  return {
    llamadas,
    registros,
    abiertos,
    cerrados,
    logs,
    herramientas,
    reloj,
    ponEstado: (e: Msg) => {
      estado = e
    },
    de: (orden: string) => llamadas.filter(l => l.orden === orden),
  }
}

const cmd = async ($: { command: { run: (x: never) => Promise<unknown> } }, args: string): Promise<string> => {
  const texto = String(((await $.command.run({ command: 'freebuff', args } as never)) as { text?: string }).text ?? '')
  await esperarEnvios() // el envío va aparte (F11): aquí se espera a que acabe para mirar lo que dejó

  return texto
}

/** El texto de `--texto=<texto>` (pegado con `=` para que un mensaje que empieza por «-» no rompa el parseo). */
const textoDe = (argv: readonly string[]): string | undefined => argv.find(a => a.startsWith('--texto='))?.slice('--texto='.length)

const valorDe = (argv: readonly string[], bandera: string): string | undefined => {
  const i = argv.indexOf(bandera)

  return i < 0 ? undefined : argv[i + 1]
}

/** Los textos de la pestaña en orden: cada Text es un trozo de fila (glifo, texto, separador). */
const textosDe = async (ui: { findAll: (x: never) => Promise<{ text?: unknown }[]> }): Promise<string[]> =>
  (await ui.findAll({ type: 'Text' } as never)).map(t => String(t.text ?? ''))

const PANE = {
  plugin: 'freebuff',
  component: 'Pane',
  requestId: PANE_ID,
  props: { title: 'freebuff', isFocused: false, bodyColumns: 80, placement: 'dock', scroll: { offset: 0, bodyRows: 30 }, view: {} },
} as const

const arrancar = async ($: { session: { start: (x: never) => Promise<unknown> } }) => {
  await $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true } as never)
}

// ---------------------------------------------------------------------------- comando

test('/freebuff se registra con immediate:true y argumentHint (corre con Claude a media respuesta)', async ($, on) => {
  const m = montar(on)
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  const reg = m.registros.find(r => r.name === 'freebuff') as { immediate?: unknown; argumentHint?: unknown } | undefined
  expect(reg?.immediate).toBe(true)
  expect(typeof reg?.argumentHint).toBe('string')
})

test('«nuevo archivo: crea x» es un mensaje, no la orden nuevo: va a enviar con carpeta y sesión de Claude Code', async ($, on) => {
  const m = montar(on)
  await cmd($ as never, 'nuevo archivo: crea x')
  expect(m.de('nuevo')).toHaveLength(0)
  const env = m.de('enviar')
  expect(env).toHaveLength(1)
  expect(textoDe(env[0].argv)).toBe('nuevo archivo: crea x')
  expect(env[0].argv).not.toContain('--texto')
  expect(valorDe(env[0].argv, '--cwd-cc')).toBe(CWD)
  expect(valorDe(env[0].argv, '--sesion-cc')).toBe(SESION)
  expect(valorDe(env[0].argv, '--motor')).toBe('freebuff')
})

test('otras palabras de orden dentro de un mensaje más largo también son mensajes', async ($, on) => {
  const m = montar(on)
  for (const t of ['off the record: borra x', 'estado de la API: revisa', 'cd', 'cerrar la ventana vieja', 'modelo de datos: crea', 'probar esto aquí']) {
    await cmd($ as never, t)
  }
  expect(m.de('enviar')).toHaveLength(6)
  expect(m.de('cerrar')).toHaveLength(0)
  expect(m.de('cd')).toHaveLength(0)
  expect(m.de('modelo')).toHaveLength(0)
  expect(m.llamadas.some(l => l.argv.includes('--ruta'))).toBe(false)
})

test('nuevo, cerrar, cd <ruta> y modelo <nombre> solo son órdenes si son el mensaje entero y llaman a consola.py', async ($, on) => {
  const m = montar(on)
  await cmd($ as never, 'nuevo')
  expect(m.de('nuevo')).toHaveLength(1)
  await cmd($ as never, 'cd C:/otra/carpeta')
  expect(valorDe(m.de('cd')[0].argv, '--ruta')).toBe('C:/otra/carpeta')
  await cmd($ as never, 'modelo Nemotron 3.5 Lightning')
  expect(valorDe(m.de('modelo')[0].argv, '--nombre')).toBe('Nemotron 3.5 Lightning')
  await cmd($ as never, 'cerrar')
  expect(m.de('cerrar')).toHaveLength(1)
  expect(m.cerrados).toEqual([PANE_ID])
  expect(m.de('enviar')).toHaveLength(0)
})

test('/freebuff a secas abre la pestaña con foco y no manda nada', async ($, on) => {
  const m = montar(on)
  await cmd($ as never, '')
  expect(m.abiertos).toHaveLength(1)
  expect(m.abiertos[0]).toMatchObject({ id: PANE_ID, title: 'freebuff', focus: true })
  expect(m.abiertos[0].columns).toBe(66)
  expect(m.de('enviar')).toHaveLength(0)
})

test('la pestaña pide un tercio del ancho del terminal (mínimo 40; 66 sin dato) para poder ensancharla', () => {
  expect(anchoPestana(200)).toBe(67)
  expect(anchoPestana(150)).toBe(50)
  expect(anchoPestana(90)).toBe(40)
  expect(anchoPestana(undefined)).toBe(66)
  expect(anchoPestana(0)).toBe(66)
})

test('la segunda apertura en la misma sesión no manda columns (no pisa el ancho que el usuario arrastró); tras cerrar, vuelve a mandarlo', async ($, on) => {
  const m = montar(on)
  await cmd($ as never, '')
  await cmd($ as never, 'crea saludo.py')
  expect(m.abiertos).toHaveLength(2)
  expect(m.abiertos[0].columns).toBe(66)
  expect('columns' in m.abiertos[1]).toBe(false)
  await cmd($ as never, 'cerrar')
  await cmd($ as never, '')
  expect(m.abiertos[2].columns).toBe(66)
})

test('la primera apertura pide un tercio del ancho del terminal que da command.run (presentation.columns)', async ($, on) => {
  const m = montar(on)
  await $.command.run({ command: 'freebuff', args: '', presentation: { isFullscreen: true, columns: 200 } } as never)
  expect(m.abiertos).toHaveLength(1)
  expect(m.abiertos[0].columns).toBe(67)
})

test('un mensaje abre la pestaña con foco (sube al frente) y devuelve UNA línea de confirmación con el nombre del motor', async ($, on) => {
  const m = montar(on)
  const texto = await cmd($ as never, 'crea saludo.py')
  expect(m.abiertos).toHaveLength(1)
  expect(m.abiertos[0].focus).toBe(true)
  expect(texto).toBe('→ mensaje enviado')
  expect(texto).not.toContain('saludo')
})

test('la apertura con foco de un mensaje sigue mandando columns solo la primera vez', async ($, on) => {
  const m = montar(on)
  await cmd($ as never, 'uno')
  await cmd($ as never, 'dos')
  expect(m.abiertos.map(a => a.focus)).toEqual([true, true])
  expect(m.abiertos[0].columns).toBe(66)
  expect('columns' in m.abiertos[1]).toBe(false)
})

test('el campo de la pestaña es el primero del anillo de foco (autoFocus) y Esc no se pide cerrar', async ($, on) => {
  const m = montar(on)
  await cmd($ as never, 'uno')
  expect(m.abiertos[0]).not.toHaveProperty('closeOnEscape')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Input', key: 'campo' }))?.props.autoFocus).toBe(true)
  await ui.unmount()
})

test('la carpeta de la pestaña se pone al día tras un enviar con otra carpeta (A guardada, sesión en B, se dibuja B)', async ($, on) => {
  const B = 'C:/proy/otra-copia'
  const m = montar(on, { estado: { ...ESTADO_VACIO, cwd: 'C:/proy/vieja' }, estadoTrasEnviar: { ...ESTADO_VACIO, cwd: B } })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  let ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await textosDe(ui)).slice(0, 2)).toEqual(['⌂ ', 'C:/proy/vieja'])
  await ui.unmount()
  await cmd($ as never, 'hola')
  expect(m.de('estado').length).toBeGreaterThanOrEqual(2)
  ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await textosDe(ui)).slice(0, 2)).toEqual(['⌂ ', B])
  await ui.unmount()
})

test('la carpeta de la pestaña se pone al día si enviar trae la carpeta aunque estado la devuelva vieja', async ($, on) => {
  montar(on, { estado: { ...ESTADO_VACIO, cwd: 'C:/proy/vieja' }, enviar: { ok: true, trabajo_id: 't1', n: 1, cwd: 'C:/proy/nueva' } })
  await cmd($ as never, 'hola')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await textosDe(ui)).slice(0, 2)).toEqual(['⌂ ', 'C:/proy/nueva'])
  await ui.unmount()
})

test('cd pone al día la carpeta de la pestaña', async ($, on) => {
  montar(on, { estado: { ...ESTADO_VACIO, cwd: 'C:/proy/vieja' }, cd: { ok: true, cwd: 'C:/proy/nueva' } })
  await cmd($ as never, 'cd C:/proy/nueva')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await textosDe(ui)).slice(0, 2)).toEqual(['⌂ ', 'C:/proy/nueva'])
  await ui.unmount()
})

test('si consola.py no puede mandar el mensaje, el aviso sale en la pestaña y en el chat (el comando ya volvió)', async ($, on) => {
  const m = montar(on, { enviar: { ok: false, aviso: 'no existe la carpeta C:/x' } })
  const texto = await cmd($ as never, 'otra cosa')
  expect(texto).toBe('→ mensaje enviado')
  expect(m.logs).toEqual(['no existe la carpeta C:/x'])
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /no existe la carpeta C:\/x/ })).toBeDefined()
  await ui.unmount()
})

// ---------------------------------------------------------------------------- seguimiento

const TRABAJANDO = (progreso: string, desde: number) => ({ trabajo_id: 't1', estado: 'trabajando', fase: 'trabajando', progreso, desde, terminado: false, archivos_cambiados: [], aviso: null, modelo: 'Nemotron 3.5 Lightning' })
const HECHO = {
  trabajo_id: 't1',
  estado: 'hecho',
  fase: 'hecho',
  progreso: 'escribiendo saludo_fb.py\n',
  desde: 40,
  terminado: true,
  final: 'Listo: creé saludo_fb.py',
  archivos_cambiados: ['saludo_fb.py'],
  aviso: null,
  modelo: 'Nemotron 3.5 Lightning',
  linea_chat: 'freebuff terminó · 1 archivo cambiado: saludo_fb.py',
}
const ESTADO_UNO = {
  ok: true,
  motor: 'freebuff',
  cwd: CWD,
  modelo: null,
  activo: true,
  mensajes: [{ n: 1, texto: 'crea saludo_fb.py', estado: 'trabajando', trabajo_id: 't1', archivos_cambiados: [] }],
}

test('el seguimiento suma el progreso nuevo, y al terminar guarda la respuesta, hace ui.log UNA vez y para el reloj', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, seguir: [TRABAJANDO('leyendo el proyecto\n', 20), TRABAJANDO('escribiendo saludo_fb.py\n', 40), HECHO] })
  await cmd($ as never, 'crea saludo_fb.py')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await m.reloj.advance(1500)
  expect(m.de('seguir')).toHaveLength(1)
  expect(valorDe(m.de('seguir')[0].argv, '--desde')).toBe('0')
  await m.reloj.advance(1500)
  expect(valorDe(m.de('seguir')[1].argv, '--desde')).toBe('20')
  expect(m.logs).toHaveLength(0)
  await m.reloj.advance(1500)
  expect(m.logs).toEqual(['terminó · 1 archivo cambiado: saludo_fb.py'])
  const cuantas = m.de('seguir').length
  await m.reloj.advance(10_000)
  expect(m.de('seguir')).toHaveLength(cuantas) // reloj parado
  expect(m.logs).toHaveLength(1)
  await ui.unmount()

  const ui2 = await $.ui.mount({ ...PANE, surface: 'terminal' })
  // terminado y con respuesta, los pasos se ocultan: «ver pasos» los enseña
  expect(await ui2.find({ type: 'Text', text: /leyendo el proyecto/ })).toBeUndefined()
  await ui2.press({ key: 'ver-pasos' })
  expect(await ui2.find({ type: 'Text', text: /leyendo el proyecto/ })).toBeDefined()
  expect(await ui2.find({ type: 'Text', text: /escribiendo saludo_fb\.py/ })).toBeDefined()
  expect(await ui2.find({ type: 'Text', text: /Listo: creé saludo_fb\.py/ })).toBeDefined()
  await ui2.unmount()
})

test('session.start pinta el historial guardado sin abrir la pestaña; si hay un trabajo activo, retoma el seguimiento', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, seguir: [HECHO] })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  expect(m.abiertos).toHaveLength(0)
  expect(m.de('estado')).toHaveLength(1)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: 'crea saludo_fb.py' })).toBeDefined()
  await ui.unmount()
  await m.reloj.advance(1500)
  expect(m.de('seguir')).toHaveLength(1)
  expect(m.logs).toHaveLength(1)
})

test('session.start y la apertura a secas leen estado con la carpeta y el id de la sesión de Claude Code, y la pestaña dibuja la carpeta que devuelve', async ($, on) => {
  const B = 'C:/proy/sesion-nueva'
  const m = montar(on, { estado: { ...ESTADO_VACIO, cwd: B } })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  const primera = m.de('estado')[0]
  expect(valorDe(primera.argv, '--cwd-cc')).toBe(CWD)
  expect(valorDe(primera.argv, '--sesion-cc')).toBe(SESION)
  let ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await textosDe(ui)).slice(0, 2)).toEqual(['⌂ ', B])
  await ui.unmount()
  const antes = m.de('estado').length
  await cmd($ as never, '')
  const ultima = m.de('estado').at(-1)!
  expect(m.de('estado').length).toBeGreaterThan(antes)
  expect(valorDe(ultima.argv, '--cwd-cc')).toBe(CWD)
  expect(valorDe(ultima.argv, '--sesion-cc')).toBe(SESION)
})

test('session.start con la conversación terminada no arranca el seguimiento ni escribe nada en el chat', async ($, on) => {
  const m = montar(on, {
    estado: { ...ESTADO_UNO, activo: false, mensajes: [{ n: 1, texto: 'hola', estado: 'hecho', trabajo_id: 't0', final: 'respuesta vieja', archivos_cambiados: ['a.py'] }] },
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  await m.reloj.advance(10_000)
  expect(m.de('seguir')).toHaveLength(0)
  expect(m.logs).toHaveLength(0)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /respuesta vieja/ })).toBeDefined()
  await ui.unmount()
})

// ---------------------------------------------------------------------------- la pestaña

test('la pestaña: carpeta arriba, la conversación, el campo con su placeholder y el botón Cerrar, en terminal y escritorio', async ($, on) => {
  montar(on, { estado: { ...ESTADO_UNO, activo: false, mensajes: [{ n: 1, texto: 'hola', estado: 'hecho', trabajo_id: 't0', final: 'respuesta completa', archivos_cambiados: [] }] } })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  for (const surface of ['terminal', 'desktop'] as const) {
    const ui = await $.ui.mount({ ...PANE, surface })
    expect((await textosDe(ui)).slice(0, 2)).toEqual(['⌂ ', CWD])
    const campo = await ui.find({ type: 'Input', key: 'campo' })
    expect(campo?.props.placeholder).toBe('Escribe a freebuff y pulsa Intro')
    expect(campo?.props.submitLabel).toBe('enviar')
    expect(await ui.find({ type: 'Button', text: 'Cerrar' })).toBeDefined()
    await ui.unmount()
  }
})

test('escribir en el campo manda el texto como /freebuff <texto> sin pasar por el chat y vacía el campo', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO })
  let ordenes = 0
  on('command.run', () => {
    ordenes++

    return { text: '' } as never
  })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await ui.input({ key: 'campo', text: 'crea otro.py', kind: 'change' })
  await ui.input({ key: 'campo', text: 'crea otro.py' })
  await esperarEnvios()
  const env = m.de('enviar')
  expect(env).toHaveLength(1)
  expect(textoDe(env[0].argv)).toBe('crea otro.py')
  expect(valorDe(env[0].argv, '--cwd-cc')).toBe(CWD)
  expect(ordenes).toBe(0)
  expect(m.logs).toHaveLength(0)
  expect((await ui.find({ type: 'Input', key: 'campo' }))?.props.value ?? '').toBe('')
  await ui.unmount()
})

test('un campo vacío no manda nada', async ($, on) => {
  const m = montar(on)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await ui.input({ key: 'campo', text: '   ' })
  expect(m.de('enviar')).toHaveLength(0)
  await ui.unmount()
})

test('el botón Cerrar cierra la pestaña con consola.py cerrar y NO para el trabajo: sigue y termina', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, seguir: [TRABAJANDO('uno\n', 4), HECHO] })
  await cmd($ as never, 'crea saludo_fb.py')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await ui.press({ key: 'Cerrar' })
  expect(m.de('cerrar')).toHaveLength(1)
  expect(m.cerrados).toEqual([PANE_ID])
  await m.reloj.advance(1500)
  await m.reloj.advance(1500)
  expect(m.de('seguir').length).toBeGreaterThanOrEqual(2)
  expect(m.logs).toEqual(['terminó · 1 archivo cambiado: saludo_fb.py'])
  await ui.unmount()
})

test('un aviso de espera o de sin modelo gratis sale en la pestaña', async ($, on) => {
  const m = montar(on, {
    estado: ESTADO_UNO,
    seguir: [{ ...TRABAJANDO('', 0), aviso: 'esperando: opencode está trabajando en esta carpeta', fase: 'esperando' }],
  })
  await cmd($ as never, 'crea saludo_fb.py')
  await m.reloj.advance(1500)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /esperando: opencode está trabajando en esta carpeta/ })).toBeDefined()
  await ui.unmount()
})

test('«sin modelo gratis» en el progreso, el aviso y la respuesta final sale una sola vez', async ($, on) => {
  const SIN = 'sin modelo gratis: todos enfriados por fallos recientes'
  const m = montar(on, {
    estado: ESTADO_UNO,
    seguir: [{ ...HECHO, estado: 'parado', fase: 'fin', progreso: `[oc] modelo: x
${SIN}
`, final: SIN, aviso: SIN, archivos_cambiados: [] }],
  })
  await cmd($ as never, 'crea saludo_oc.py')
  await m.reloj.advance(1500)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const textos = (await ui.findAll({ type: 'Text' })).filter(t => String(t.text ?? '').includes(SIN))
  expect(textos).toHaveLength(1)
  await ui.unmount()
})

// ---------------------------------------------------------------------------- lo que ve Claude

test('la herramienta freebuff_resultado se registra y contesta con el texto de consola.py leer', async ($, on) => {
  const m = montar(on, { leer: '[1] tú: hola\n  archivos cambiados: a.py\n' })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  const spec = m.herramientas.find(t => t.name === 'freebuff_resultado') as { description?: string; inputSchema?: { properties?: Record<string, unknown> } } | undefined
  expect(spec).toBeDefined()
  expect(spec?.inputSchema?.properties).toHaveProperty('ultimos')
  const r = (await $.tool.call({ tool: HERRAMIENTA_MCP, ultimos: 3 } as never)) as { result?: unknown; text?: string }
  expect(JSON.stringify(r)).toContain('archivos cambiados: a.py')
  const leer = m.de('leer')
  expect(leer).toHaveLength(1)
  expect(valorDe(leer[0].argv, '--ultimos')).toBe('3')
  await $.tool.call({ tool: HERRAMIENTA_MCP } as never)
  expect(m.de('leer')[1].argv).not.toContain('--ultimos')
})

test('prompt.compose añade UNA línea: lo de /freebuff lo hace freebuff y se lee con freebuff_resultado', async ($, on) => {
  montar(on)
  on('prompt.compose', () => ({ sections: [{ id: 'intro', text: 'base', scope: 'shared' }] }) as never)
  const r = await $.prompt.compose({ model: 'm', promptModel: 'm', surfaces: [], tools: [], outputStyle: null, traits: [] } as never)
  const mia = r.sections.filter(s => s.id.startsWith('freebuff:'))
  expect(mia).toHaveLength(1)
  expect(mia[0].text.split('\n')).toHaveLength(1)
  expect(mia[0].text).toContain('/freebuff')
  expect(mia[0].text).toContain('freebuff_resultado')
  expect(r.sections.find(s => s.id === 'intro')).toBeDefined()
})

// ---------------------------------------------------------------------------- lo de hoy sigue igual

test('on, off, auto y estado siguen siendo órdenes y no tocan consola.py', async ($, on) => {
  const m = montar(on)
  on('fs.write', () => ({ value: undefined }) as never)
  on('fs.exists', () => ({ value: false }))
  expect(await cmd($ as never, 'on')).toContain('encendido')
  expect(await cmd($ as never, 'auto')).toContain('automático')
  expect(await cmd($ as never, 'estado')).toContain('agentes')
  expect(m.llamadas.map(l => l.orden)).toEqual(['estado']) // solo la línea de la pestaña
  expect(await cmd($ as never, 'off')).toContain('apagado')
  expect(m.llamadas).toHaveLength(1)
})

test('freebuff no tiene «probar»: es un mensaje para el motor; «on <algo>» que no es un modelo también', async ($, on) => {
  const m = montar(on)
  on('fs.write', () => ({ value: undefined }) as never)
  expect(await cmd($ as never, 'probar')).toBe('→ mensaje enviado')
  expect(m.de('enviar')).toHaveLength(1)
  expect(textoDe(m.de('enviar')[0].argv)).toBe('probar')
  expect(await cmd($ as never, 'on algo')).toBe('→ mensaje enviado')
  expect(m.de('enviar')).toHaveLength(2)
})

test('«modelo» con el nombre en varias palabras es una orden; con dos puntos es un mensaje', async ($, on) => {
  const m = montar(on)
  await cmd($ as never, 'modelo de datos: crea x')
  expect(m.de('modelo')).toHaveLength(0)
  expect(m.de('enviar')).toHaveLength(1)
})

// ---------------------------------------------------------------------------- T20: panel de cierre

const escribirYEnviar = async (ui: { input: (x: never) => Promise<unknown> }, texto: string) => {
  await ui.input({ key: 'campo', text: texto, kind: 'change' } as never)
  await ui.input({ key: 'campo', text: texto } as never)
  await esperarEnvios()
}
const valorCampo = async (ui: { find: (x: never) => Promise<{ props: Record<string, unknown> } | undefined> }): Promise<string> =>
  String((await ui.find({ type: 'Input', key: 'campo' } as never))?.props.value ?? '')

test('campo: «/opencode <texto>» se trata como esa orden (command.run de opencode), no va al motor de esta pestaña', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO })
  const ordenes: { command: string; args: string }[] = []
  on('command.run', (_$, e) => {
    ordenes.push({ command: e.command, args: e.args })

    return { text: '→ mensaje 1 enviado' } as never
  })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/opencode haz algo')
  expect(ordenes).toEqual([{ command: 'opencode', args: 'haz algo' }])
  expect(m.de('enviar')).toHaveLength(0)
  expect(await valorCampo(ui)).toBe('')
  await ui.unmount()
})

test('campo: «/freebuff <texto>» manda el texto a este motor y «/freebuff» a secas no manda nada', async ($, on) => {
  const m = montar(on)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/freebuff crea hola.py')
  expect(m.de('enviar')).toHaveLength(1)
  expect(textoDe(m.de('enviar')[0].argv)).toBe('crea hola.py')
  await escribirYEnviar(ui, '/freebuff')
  expect(m.de('enviar')).toHaveLength(1)
  expect(await valorCampo(ui)).toBe('')
  await ui.unmount()
})

test('campo: otra orden con barra (/clear, /modelos) no se manda: el texto se queda y la pestaña dice que es el campo del motor', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO })
  let ordenes = 0
  on('command.run', () => {
    ordenes++

    return { text: '' } as never
  })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/clear')
  expect(m.de('enviar')).toHaveLength(0)
  expect(ordenes).toBe(0)
  expect(await valorCampo(ui)).toBe('/clear')
  expect(await ui.find({ type: 'Text', text: 'esto es el campo de freebuff: pulsa Esc para volver al chat' })).toBeDefined()
  await escribirYEnviar(ui, '/modelos ver')
  expect(m.de('enviar')).toHaveLength(0)
  expect(await valorCampo(ui)).toBe('/modelos ver')
  // al editar el texto, el aviso del campo se va
  await ui.input({ key: 'campo', text: 'hola', kind: 'change' } as never)
  expect(await ui.find({ type: 'Text', text: /esto es el campo de freebuff/ })).toBeUndefined()
  await ui.unmount()
})

test('campo: si enviar dice ok:false el texto se queda; el aviso «sigue con el mensaje anterior» desaparece cuando ese trabajo termina', async ($, on) => {
  const AVISO = 'freebuff sigue con el mensaje anterior; espera a que acabe'
  const m = montar(on, { estado: ESTADO_UNO, enviar: { ok: false, aviso: AVISO }, seguir: [HECHO] })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, 'otra cosa mientras trabaja')
  expect(m.de('enviar')).toHaveLength(1)
  await m.reloj.advance(300) // el campo vuelve a su texto tras el dibujo intermedio
  expect(await valorCampo(ui)).toBe('otra cosa mientras trabaja')
  expect(await ui.find({ type: 'Text', text: /sigue con el mensaje anterior/ })).toBeDefined()
  await m.reloj.advance(1500)
  await m.reloj.advance(1500)
  expect(await ui.find({ type: 'Text', text: /sigue con el mensaje anterior/ })).toBeUndefined()
  expect(await valorCampo(ui)).toBe('otra cosa mientras trabaja')
  await ui.unmount()
})

test('un texto que empieza por «-» llega entero a consola.py con --texto=', async ($, on) => {
  const m = montar(on)
  await cmd($ as never, '-arregla esto')
  expect(m.de('enviar')[0].argv).toContain('--texto=-arregla esto')
})

test('los textos propios no llevan el nombre del motor delante (Claude Code ya lo pone)', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, seguir: [{ ...HECHO, linea_chat: 'freebuff terminó · 2 archivos cambiados: a.py, b.py' }] })
  expect(await cmd($ as never, 'nuevo')).toBe('conversación nueva.')
  expect(await cmd($ as never, 'crea algo')).toBe('→ mensaje enviado')
  await m.reloj.advance(1500)
  expect(m.logs).toEqual(['terminó · 2 archivos cambiados: a.py, b.py'])
})

test('la línea del chat de «paró» tampoco repite el motor', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, seguir: [{ ...HECHO, estado: 'parado', linea_chat: 'freebuff paró: sin modelo gratis' }] })
  await cmd($ as never, 'otra')
  await m.reloj.advance(1500)
  expect(m.logs).toEqual(['paró: sin modelo gratis'])
})

test('«estado» termina con la línea de la pestaña: carpeta, mensajes y estado del último', async ($, on) => {
  montar(on, { estado: { ...ESTADO_UNO, activo: false, mensajes: [{ n: 1, texto: 'a', estado: 'hecho', trabajo_id: 't0', archivos_cambiados: [] }, { n: 2, texto: 'b', estado: 'trabajando', trabajo_id: 't1', archivos_cambiados: [] }] } })
  on('fs.write', () => ({ value: undefined }) as never)
  on('fs.exists', () => ({ value: false }))
  const lineas = (await cmd($ as never, 'estado')).split('\n')
  expect(lineas.at(-1)).toBe(`pestaña: carpeta ${CWD} · 2 mensajes · último: trabajando`)
})

test('«on <texto>» solo es orden si vale; si no, es un mensaje para el motor', async ($, on) => {
  const m = montar(on)
  on('fs.write', () => ({ value: undefined }) as never)
  expect(await cmd($ as never, 'on hola mundo, revisa x')).toBe('→ mensaje enviado')
  expect(textoDe(m.de('enviar')[0].argv)).toBe('on hola mundo, revisa x')
  expect(await cmd($ as never, 'on Nemotron 3.5 Lightning')).not.toContain('→ mensaje')
  expect(m.de('enviar')).toHaveLength(1)
})

test('«modelo <x>» que consola.py dice que no es un modelo se manda entero como mensaje', async ($, on) => {
  const m = montar(on, { modelo: { ok: false, codigo: 'no_es_modelo', error: 'no es un modelo' } })
  expect(await cmd($ as never, 'modelo foo')).toBe('→ mensaje enviado')
  expect(m.de('modelo')).toHaveLength(1)
  expect(textoDe(m.de('enviar')[0].argv)).toBe('modelo foo')
})

test('al ajustar a la pestaña, las líneas se parten por espacios y una ruta sin espacios por «\\»', async ($, on) => {
  const texto = 'revisa el archivo importante dentro de la carpeta compartida y dime qué función falla primero'
  const ruta = 'C:\\aaaaaaaaaa\\bbbbbbbbbb\\cccccccccc\\dddddddddd\\eeeeeeeeee.py'
  const mensajes = [{ n: 1, texto: `${texto} ${ruta}`, estado: 'hecho', trabajo_id: 't9', final: '', archivos_cambiados: [] }]
  montar(on, { estado: { ...ESTADO_UNO, activo: false, mensajes } })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  const ui = await $.ui.mount({ ...PANE, props: { ...PANE.props, bodyColumns: 40 }, surface: 'terminal' })
  // solo las filas del mensaje: entre su › y la regla de abajo (sin las sangrías)
  const todos = await textosDe(ui)
  const ini = todos.findIndex(t => t.startsWith('›'))
  const fin = todos.findIndex((t, i) => i > ini && /^[─━]+$/.test(t))
  const filas = todos.slice(ini + 1, fin).filter(t => t.trim() !== '')
  expect(filas.every(f => f.length <= 40)).toBe(true)
  const palabras = filas.join(' ').split(' ')
  for (const p of texto.split(' ')) expect(palabras).toContain(p)
  const deLaRuta = filas.slice(filas.findIndex(f => f.startsWith('C:\\')))
  expect(deLaRuta.join('')).toBe(ruta)
  expect(deLaRuta.slice(0, -1).every(f => f.endsWith('\\'))).toBe(true)
  await ui.unmount()
})

test('«estado» resume el JSON de fb.py en llano (horas y último trabajo) y no lo vuelca crudo', async ($, on) => {
  montar(on, { estado: ESTADO_UNO, fb: j({ horas_restantes: 3.3333, trabajos: [{ id: 'a', estado: 'hecho', modelo: 'GLM' }, { id: 'b', estado: 'parado', modelo: 'Nemotron 3.5 Lightning' }] }) })
  on('fs.exists', () => ({ value: true }))
  const r = await cmd($ as never, 'estado')
  expect(r).toContain('Horas de freebuff: quedan 3,3 h · último trabajo: parado (Nemotron 3.5 Lightning).')
  expect(r).not.toContain('horas_restantes')
  expect(r).not.toContain('{')
  expect(r.split('\n').at(-1)).toBe(`pestaña: carpeta ${CWD} · 1 mensaje · último: trabajando`)
})


// ---------------------------------------------------------------------------- T23: panel de cierre, 2.ª vuelta

const NL = String.fromCharCode(10)
const INTERNO = 'registered /freebuff but no command.run hook answered it: add on("command.run"…) to the plugin'

test('T23 campo: «/freebuff estado» y «/freebuff cd <ruta>» se atienden directo, sin pasar por $.command.run, y contestan en la pestaña', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, cd: { ok: true, cwd: 'C:/otra/carpeta' } })
  on('fs.write', () => ({ value: undefined }) as never)
  on('fs.exists', () => ({ value: false }))
  let ordenes = 0
  on('command.run', () => {
    ordenes++
    throw new Error(INTERNO)
  })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/freebuff estado')
  expect(await ui.find({ type: 'Text', text: /pestaña: carpeta/ })).toBeDefined()
  expect(await valorCampo(ui)).toBe('')
  await escribirYEnviar(ui, '/freebuff cd C:/otra/carpeta')
  expect(valorDe(m.de('cd')[0].argv, '--ruta')).toBe('C:/otra/carpeta')
  expect(await ui.find({ type: 'Text', text: /^carpeta cambiada a C:\/otra\/carpeta$/ })).toBeDefined() // la nota lleva la ruta
  expect(ordenes).toBe(0)
  expect(await ui.find({ type: 'Text', text: /registered/ })).toBeUndefined()
  await ui.unmount()
})

test('T23 campo: «/freebuff nuevo» y «/freebuff cerrar» también se atienden directo', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO })
  let ordenes = 0
  on('command.run', () => {
    ordenes++
    throw new Error(INTERNO)
  })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/freebuff nuevo')
  expect(m.de('nuevo')).toHaveLength(1)
  expect(await ui.find({ type: 'Text', text: 'conversación nueva.' })).toBeDefined()
  expect(ordenes).toBe(0)
  await ui.unmount()
})

test('T23 campo: una orden del OTRO motor que sale bien dice «→ opencode abierto: pulsa Esc y escribe /opencode en el chat para verlo»', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO })
  on('command.run', () => ({ text: '→ mensaje 1 enviado' }) as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/opencode haz algo')
  expect(await ui.find({ type: 'Text', text: '→ opencode abierto: pulsa Esc y escribe /opencode en el chat para verlo' })).toBeDefined()
  expect(m.de('enviar')).toHaveLength(0)
  expect(await valorCampo(ui)).toBe('')
  await ui.unmount()
})

test('T23 campo: si $.command.run falla con la orden del OTRO motor, la pestaña lo dice en español y el campo queda vacío', async ($, on) => {
  montar(on, { estado: ESTADO_UNO })
  on('command.run', () => {
    throw new Error('registered /opencode but no command.run hook answered it: add on("command.run"…) to the plugin')
  })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/opencode haz algo')
  expect(await ui.find({ type: 'Text', text: /escríbelo en el chat \(pulsa Esc\)/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /registered/ })).toBeUndefined()
  expect(await valorCampo(ui)).toBe('')
  await ui.unmount()
})

test('T23 «cd <frase>» con una ruta que no existe y con espacios va entero al motor como mensaje', async ($, on) => {
  const m = montar(on, { cd: { ok: false, error: 'no existe la carpeta src y arregla el test' } })
  expect(await cmd($ as never, 'cd src y arregla el test')).toBe('→ mensaje enviado')
  expect(m.de('cd')).toHaveLength(1)
  expect(textoDe(m.de('enviar')[0].argv)).toBe('cd src y arregla el test')
})

test('T23 «cd <ruta>» sin espacios que no existe sigue siendo una orden que falla, y desde el campo el texto no se acumula (queda vacío)', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, cd: { ok: false, error: 'no existe la carpeta C:/no/existe' } })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/freebuff cd C:/no/existe')
  expect(m.de('enviar')).toHaveLength(0)
  expect(await ui.find({ type: 'Text', text: /no existe la carpeta C:\/no\/existe/ })).toBeDefined()
  expect(await valorCampo(ui)).toBe('')
  await ui.unmount()
})

test('T23 campo: «/freebuff cd src y arregla el test» llega al motor y vacía el campo', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, cd: { ok: false, error: 'no existe la carpeta src y arregla el test' } })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/freebuff cd src y arregla el test')
  expect(textoDe(m.de('enviar')[0].argv)).toBe('cd src y arregla el test')
  expect(await valorCampo(ui)).toBe('')
  await ui.unmount()
})

test('T23 el nombre del modelo se acorta en el PROGRESO', async ($, on) => {
  const largo = 'nvidia/nvidia/nemotron-3-ultra-550b-a55b'
  const m = montar(on, { estado: ESTADO_UNO, seguir: [{ ...HECHO, terminado: false, estado: 'trabajando', progreso: `modelo: ${largo}${NL}`, final: '' }] })
  await cmd($ as never, 'crea saludo_oc.py')
  const ui = await $.ui.mount({ ...PANE, props: { ...PANE.props, bodyColumns: 120 }, surface: 'terminal' })
  await m.reloj.advance(1500)
  expect(await ui.find({ type: 'Text', text: 'modelo: nemotron-3-ultra' })).toBeDefined()
  await ui.unmount()
})

test('T23 la respuesta final de la pestaña sale literal (el pie es lo único que se acorta)', async ($, on) => {
  const largo = 'nvidia/nvidia/nemotron-3-ultra-550b-a55b'
  const final = `Hecho con modelo: ${largo}.${NL}---${NL}modelo: ${largo} · 143 s · 3 pasos · 70924 tokens · coste 0`
  const mensajes = [{ n: 1, texto: 'hola', estado: 'hecho', trabajo_id: 't9', final, archivos_cambiados: [] }]
  montar(on, { estado: { ...ESTADO_UNO, activo: false, mensajes } })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  const ui2 = await $.ui.mount({ ...PANE, props: { ...PANE.props, bodyColumns: 120 }, surface: 'terminal' })
  expect(await ui2.find({ type: 'Text', text: `Hecho con modelo: ${largo}.` })).toBeDefined()
  await ui2.unmount()
})

test('T23 las filas de la pestaña dejan una columna libre junto al borde (nunca llenan bodyColumns)', async ($, on) => {
  const texto = 'palabra '.repeat(30).trim()
  const mensajes = [{ n: 1, texto, estado: 'hecho', trabajo_id: 't9', final: '', archivos_cambiados: [] }]
  montar(on, { estado: { ...ESTADO_UNO, activo: false, mensajes } })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  const ui = await $.ui.mount({ ...PANE, props: { ...PANE.props, bodyColumns: 50 }, surface: 'terminal' })
  const filas = (await ui.findAll({ type: 'Text' })).map(t => String(t.text ?? ''))
  expect(filas.every(f => f.length < 50)).toBe(true)
  await ui.unmount()
})

test('T23 si el driver no pudo listar la carpeta, la pestaña enseña el aviso y los archivos «según el motor», sin decir ninguno', async ($, on) => {
  const mensajes = [{ n: 1, texto: 'haz x', estado: 'hecho', trabajo_id: 't9', final: 'Hecho.', archivos_cambiados: [], aviso_carpeta: 'no se pudieron listar los archivos: usa cd a una carpeta de proyecto', archivos_segun_motor: ['a.py', 'b.txt'] }]
  montar(on, { estado: { ...ESTADO_UNO, activo: false, mensajes } })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  const ui = await $.ui.mount({ ...PANE, props: { ...PANE.props, bodyColumns: 120 }, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /no se pudieron listar los archivos/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: 'archivos (según el motor): a.py, b.txt' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /archivos cambiados|ninguno/ })).toBeUndefined()
  await ui.unmount()
})

// ---------------------------------------------------------------------------- T27: panel de cierre 3

test('T27 campo: una orden que falla (cd inexistente) deja el campo VACÍO y el error sale en la pestaña: el texto no se acumula', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, cd: { ok: false, error: 'no existe la carpeta C:/no/existe' } })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/freebuff cd C:/no/existe')
  expect(m.de('enviar')).toHaveLength(0)
  expect(await ui.find({ type: 'Text', text: /no existe la carpeta C:\/no\/existe/ })).toBeDefined()
  expect(await valorCampo(ui)).toBe('')
  // lo que se escribe después no queda pegado detrás de la orden fallida
  await ui.input({ key: 'campo', text: 'hola', kind: 'change' } as never)
  expect(await valorCampo(ui)).toBe('hola')
  await ui.unmount()
})

test('T27 campo: una orden del OTRO motor que falla deja el campo vacío y lo explica en la pestaña', async ($, on) => {
  montar(on, { estado: ESTADO_UNO })
  on('command.run', () => {
    throw new Error('registered /opencode but no command.run hook answered it')
  })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/opencode haz algo')
  expect(await ui.find({ type: 'Text', text: /escríbelo en el chat \(pulsa Esc\)/ })).toBeDefined()
  expect(await valorCampo(ui)).toBe('')
  await ui.unmount()
})

test('T27 campo: una orden que sale bien (nuevo) también deja el campo vacío', async ($, on) => {
  montar(on, { estado: ESTADO_UNO })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/freebuff nuevo')
  expect(await ui.find({ type: 'Text', text: 'conversación nueva.' })).toBeDefined()
  expect(await valorCampo(ui)).toBe('')
  await ui.unmount()
})

test('T27 campo: un mensaje normal que el motor no recibe (ocupado) se queda en el campo y el aviso sale en la pestaña', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, enviar: { ok: false, aviso: 'freebuff sigue con el mensaje anterior; espera a que acabe' } })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, 'texto largo con «comillas» y tildes')
  expect(m.de('enviar')).toHaveLength(1)
  await m.reloj.advance(300)
  expect(await valorCampo(ui)).toBe('texto largo con «comillas» y tildes')
  expect(await ui.find({ type: 'Text', text: /sigue con el mensaje anterior/ })).toBeDefined()
  // un segundo intento con el mismo texto sigue sin vaciarlo
  await escribirYEnviar(ui, 'texto largo con «comillas» y tildes')
  await m.reloj.advance(300)
  expect(await valorCampo(ui)).toBe('texto largo con «comillas» y tildes')
  await ui.unmount()
})

test('T27 campo: /opencode <texto> dice la verdad: la pestaña no sube mientras este campo tiene el teclado', async ($, on) => {
  montar(on, { estado: ESTADO_UNO })
  on('command.run', () => ({ text: '→ mensaje 1 enviado' }) as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/opencode haz algo')
  expect(await ui.find({ type: 'Text', text: '→ opencode abierto: pulsa Esc y escribe /opencode en el chat para verlo' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /pestaña de opencode abierta|mira su pestaña/ })).toBeUndefined()
  await ui.unmount()
})

test('T27 campo: /opencode a secas dice lo mismo (abierto: pulsa Esc y escribe /opencode en el chat)', async ($, on) => {
  montar(on, { estado: ESTADO_UNO })
  on('command.run', () => ({}) as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/opencode')
  expect(await ui.find({ type: 'Text', text: '→ opencode abierto: pulsa Esc y escribe /opencode en el chat para verlo' })).toBeDefined()
  expect(await valorCampo(ui)).toBe('')
  await ui.unmount()
})

const estadoCon = (mensajes: unknown[]) => ({ ...ESTADO_UNO, activo: false, mensajes })

test('T27 la línea de estado usa el plural bien: 1 mensaje / 2 mensajes', async ($, on) => {
  montar(on, { estado: estadoCon([{ n: 1, texto: 'a', estado: 'hecho', trabajo_id: 't0', archivos_cambiados: [] }]) })
  on('fs.write', () => ({ value: undefined }) as never)
  on('fs.exists', () => ({ value: false }))
  expect((await cmd($ as never, 'estado')).split('\n').at(-1)).toBe(`pestaña: carpeta ${CWD} · 1 mensaje · último: hecho`)
})

test('T27 la línea de estado no cuenta las notas de la pestaña ni dice «nota»', async ($, on) => {
  const nota = { n: 0, texto: 'carpeta cambiada a C:/x', estado: 'nota', trabajo_id: null, archivos_cambiados: [] }
  montar(on, { estado: estadoCon([nota, { n: 1, texto: 'a', estado: 'hecho', trabajo_id: 't0', archivos_cambiados: [] }, nota]) })
  on('fs.write', () => ({ value: undefined }) as never)
  on('fs.exists', () => ({ value: false }))
  const linea = (await cmd($ as never, 'estado')).split('\n').at(-1)
  expect(linea).toBe(`pestaña: carpeta ${CWD} · 1 mensaje · último: hecho`)
  expect(linea).not.toMatch(/nota/)
})

test('T27 la línea de estado con solo notas dice «ningún mensaje»', async ($, on) => {
  montar(on, { estado: estadoCon([{ n: 0, texto: 'conversación nueva.', estado: 'nota', trabajo_id: null, archivos_cambiados: [] }]) })
  on('fs.write', () => ({ value: undefined }) as never)
  on('fs.exists', () => ({ value: false }))
  expect((await cmd($ as never, 'estado')).split('\n').at(-1)).toBe(`pestaña: carpeta ${CWD} · 0 mensajes · último: ninguno`)
})

test('T30 la respuesta sale literal, pie incluido (el pie corto lo escribe el motor en final.md)', async ($, on) => {
  const largo = 'nvidia/nvidia/nemotron-3-ultra-550b-a55b'
  const final = `Usé modelo: ${largo} y 1 pasos de prueba.${NL}---${NL}modelo: ${largo} · 12 s · 1 pasos · 700 tokens · coste 0`
  montar(on, { estado: estadoCon([{ n: 1, texto: 'hola', estado: 'hecho', trabajo_id: 't9', final, archivos_cambiados: [] }]) })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  const ui = await $.ui.mount({ ...PANE, props: { ...PANE.props, bodyColumns: 120 }, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: `Usé modelo: ${largo} y 1 pasos de prueba.` })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: `modelo: ${largo} · 12 s · 1 pasos · 700 tokens · coste 0` })).toBeDefined()
  await ui.unmount()
})

test('T27 nuevo muestra el aviso que devuelve consola.py (un trabajo seguía en marcha) en el comando y en la pestaña', async ($, on) => {
  const AVISO = 'El mensaje que estaba en marcha acabará en su carpeta, pero su respuesta ya no saldrá en la pestaña.'
  montar(on, { estado: ESTADO_UNO, nuevo: { ok: true, aviso: AVISO } })
  const texto = await cmd($ as never, 'nuevo')
  expect(texto).toBe(`conversación nueva. ${AVISO}`)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /acabará en su carpeta/ })).toBeDefined()
  await ui.unmount()
})

test('T27 nuevo sin aviso sigue diciendo solo «conversación nueva.»', async ($, on) => {
  montar(on, { estado: ESTADO_UNO })
  expect(await cmd($ as never, 'nuevo')).toBe('conversación nueva.')
})

// ---------------------------------------------------------------------------- T32: pestañas (panel 4)

test('T32 campo: el texto que el motor no recibe se dibuja con OTRO valor y luego el suyo (si no, el Input se queda vacío), sin cambiar la key', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, enviar: { ok: false, aviso: 'no existe la carpeta C:/x' } })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, 'hola')
  // justo tras el fallo el campo enseña algo distinto de lo que tenía, para que el Input lo vuelva a dibujar
  const intermedio = await valorCampo(ui)
  expect(intermedio).not.toBe('hola')
  expect(intermedio.startsWith('hola')).toBe(true)
  await m.reloj.advance(300)
  expect(await valorCampo(ui)).toBe('hola')
  expect(await ui.find({ type: 'Input', key: 'campo' })).toBeDefined()
  await ui.unmount()
})

test('T32 campo: si el usuario escribe mientras tanto, el texto devuelto no pisa lo que tecleó', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, enviar: { ok: false, aviso: 'no existe la carpeta C:/x' } })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, 'hola')
  await ui.input({ key: 'campo', text: 'hola y más', kind: 'change' } as never)
  await m.reloj.advance(300)
  expect(await valorCampo(ui)).toBe('hola y más')
  await ui.unmount()
})

test('T32 campo: un mensaje con la carpeta borrada (no existe) también se queda en el campo', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, enviar: { ok: false, error: 'no existe la carpeta C:/borrada' } })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, 'arregla el título «Inicio»')
  await m.reloj.advance(300)
  expect(await valorCampo(ui)).toBe('arregla el título «Inicio»')
  expect(await ui.find({ type: 'Text', text: /no existe la carpeta C:\/borrada/ })).toBeDefined()
  await ui.unmount()
})

test('T32 campo: /opencode dice exactamente qué hacer: Esc y escribirlo en el chat', async ($, on) => {
  montar(on, { estado: ESTADO_UNO })
  on('command.run', () => ({ text: '→ mensaje 1 enviado' }) as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/opencode')
  expect(await ui.find({ type: 'Text', text: '→ opencode abierto: pulsa Esc y escribe /opencode en el chat para verlo' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /Esc para verlo/ })).toBeUndefined()
  await ui.unmount()
})

test('T32 campo: la respuesta de una orden del OTRO motor lleva delante su nombre', async ($, on) => {
  montar(on, { estado: ESTADO_UNO })
  on('command.run', () => ({ text: 'apagado: los agentes salen como siempre.' }) as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/opencode off')
  expect(await ui.find({ type: 'Text', text: 'opencode: apagado: los agentes salen como siempre.' })).toBeDefined()
  await ui.unmount()
})

test('T32 campo: si la respuesta del OTRO motor ya empieza por su nombre no se repite', async ($, on) => {
  montar(on, { estado: ESTADO_UNO })
  on('command.run', () => ({ text: 'opencode: apagado.' }) as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/opencode off')
  expect(await ui.find({ type: 'Text', text: 'opencode: apagado.' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /opencode: opencode/ })).toBeUndefined()
  await ui.unmount()
})

const nota32 = (texto: string) => ({ n: null, texto, estado: 'nota', trabajo_id: null, archivos_cambiados: [] })

test('T32 las notas «carpeta cambiada a …» seguidas se juntan en la última', async ($, on) => {
  montar(on, { estado: { ...ESTADO_VACIO, cwd: 'C:/z', mensajes: [nota32('carpeta cambiada a C:/a'), nota32('carpeta cambiada a C:/b'), nota32('carpeta cambiada a C:/c')] } })
  await cmd($ as never, '')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: 'carpeta cambiada a C:/c' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /C:\/a|C:\/b/ })).toBeUndefined()
  await ui.unmount()
})

test('P1 la nota de carpeta lleva siempre la ruta, aunque sea la de la cabecera', async ($, on) => {
  montar(on, { estado: { ...ESTADO_VACIO, cwd: 'C:/proy/copia', mensajes: [nota32('carpeta cambiada a C:/otra'), nota32(String.raw`carpeta cambiada a C:\proy\copia`)] } })
  await cmd($ as never, '')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: String.raw`carpeta cambiada a C:\proy\copia` })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^carpeta cambiada$/ })).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: /C:\/otra/ })).toBeUndefined() // las seguidas se juntan en la última
  await ui.unmount()
})

test('T32 las notas de carpeta separadas por un mensaje no se juntan', async ($, on) => {
  const msg = { n: 1, texto: 'hola', estado: 'hecho', trabajo_id: 't1', archivos_cambiados: [] }
  montar(on, { estado: { ...ESTADO_VACIO, cwd: 'C:/z', activo: false, mensajes: [nota32('carpeta cambiada a C:/a'), msg, nota32('carpeta cambiada a C:/b')] } })
  await cmd($ as never, '')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: 'carpeta cambiada a C:/a' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: 'carpeta cambiada a C:/b' })).toBeDefined()
  await ui.unmount()
})
// ---------------------------------------------------------------------------- motores-perfectos T3: tiempo, pasos, línea del chat, leves

const montado = async ($: unknown, on: Parameters<typeof montar>[0], g: Guion) => {
  const m = montar(on, g)
  await cmd($ as never, 'crea saludo_fb.py')
  await m.reloj.advance(1500)

  return m
}

test('MP3 las líneas viejas «… [completed]» salen como «paso N · …» sin [completed]; las nuevas, tal cual', async ($, on) => {
  const prog = ['10:01:00 skill [completed]', '10:01:06 bash python x.py… [completed]', '10:02:52 write foo.md [error] PermissionDeniedError(x)', 'paso 4 · read a.py · 3 s', ''].join(NL)
  const m = await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO(prog, 90), segundos: 12 }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: '10:01:00 paso 1 · skill' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: '10:01:06 paso 2 · bash python x.py…' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: '10:02:52 paso 3 · write foo.md · error: PermissionDeniedError(x)' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: 'paso 4 · read a.py · 3 s' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /completed/ })).toBeUndefined()
  expect(m.de('seguir').length).toBeGreaterThan(0)
  await ui.unmount()
})

test('MP3 mientras trabaja la pestaña dice «trabajando · 1 min 12 s» y se pone al día en cada vuelta', async ($, on) => {
  const m = await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO('', 0), segundos: 72 }, { ...TRABAJANDO('', 0), segundos: 74 }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: 'trabajando · 1 min 12 s' })).toBeDefined()
  await m.reloj.advance(1500)
  expect(await ui.find({ type: 'Text', text: 'trabajando · 1 min 14 s' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: 'trabajando · 1 min 12 s' })).toBeUndefined()
  await ui.unmount()
})

test('MP3 al acabar la pestaña dice «terminó en 1 min 42 s» una sola vez, también si el progreso ya lo trae', async ($, on) => {
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...HECHO, segundos: 102 }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.findAll({ type: 'Text', text: 'terminó en 1 min 42 s' })).toHaveLength(1)
  expect(await ui.find({ type: 'Text', text: /Listo: creé saludo_fb\.py/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^trabajando/ })).toBeUndefined()
  await ui.unmount()
})

test('A3 el «terminó en» sube al resumen justo debajo del mensaje (antes de la respuesta), aunque venga en el progreso, y sin repetirse', async ($, on) => {
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...HECHO, progreso: `paso 1 · write a.py · 2 s${NL}terminó en 4 min 58 s${NL}`, final: 'RESPUESTA LARGA FIN', segundos: 298 }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const textos = (await ui.findAll({ type: 'Text' })).map((n: { text?: string }) => String(n.text ?? ''))
  const iMensaje = textos.findIndex(t => t === 'crea saludo_fb.py')
  const iFinal = textos.findIndex(t => /RESPUESTA LARGA FIN/.test(t))
  const iTiempo = textos.findIndex(t => /terminó en 4 min 58 s/.test(t))
  expect(iFinal).toBeGreaterThanOrEqual(0)
  expect(iTiempo).toBeGreaterThan(iMensaje)
  expect(iTiempo).toBeLessThan(iFinal)
  expect(textos.filter(t => /terminó en 4 min 58 s/.test(t))).toHaveLength(1)
  await ui.unmount()
})

test('MP3 si fb.py ya escribió «terminó en …» en el progreso, no se repite', async ($, on) => {
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...HECHO, progreso: `paso 1 · write a.py · 2 s${NL}terminó en 1 min 42 s${NL}`, segundos: 102 }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.findAll({ type: 'Text', text: /terminó en 1 min 42 s/ })).toHaveLength(1)
  await ui.unmount()
})

test('MP3 un trabajo parado dice «paró tras …» y el tiempo de un historial guardado también sale', async ($, on) => {
  montar(on, { estado: estadoCon([{ n: 1, texto: 'hola', estado: 'hecho', trabajo_id: 't0', final: 'respuesta', segundos: 5, archivos_cambiados: [] }, { n: 2, texto: 'otra', estado: 'parado', trabajo_id: 't2', final: 'sin modelo gratis: x', aviso: 'sin modelo gratis: x', segundos: 61, archivos_cambiados: [] }]) })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: 'terminó en 5 s' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: 'paró tras 1 min 1 s' })).toBeDefined()
  await ui.unmount()
})

test('MP3 la línea del chat al acabar viene de consola.py, sin «freebuff:» repetido y nunca de más de 140 caracteres', async ($, on) => {
  const m = await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...HECHO, linea_chat: `freebuff terminó en 1 min 42 s · ${'x'.repeat(300)} · entera en la pestaña` }] })
  expect(m.logs).toHaveLength(1)
  expect(m.logs[0].startsWith('terminó en 1 min 42 s · xxx')).toBe(true)
  expect(m.logs[0].length).toBeLessThanOrEqual(140)
})

test('MP3 la línea del chat de un trabajo normal es «terminó en X · inicio · entera en la pestaña»', async ($, on) => {
  const m = await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...HECHO, linea_chat: 'freebuff terminó en 1 min 42 s · Listo: creé saludo_fb.py · entera en la pestaña' }] })
  expect(m.logs).toEqual(['terminó en 1 min 42 s · Listo: creé saludo_fb.py · entera en la pestaña'])
})

test('MP3 una espera por cuota y un paso bloqueado salen tal cual los deja el motor', async ($, on) => {
  const prog = ['paso 2 · write /x/y · 1 s · bloqueado: fuera de la carpeta', 'esperando: nemotron pidió esperar 44 s por cuota · quedan 30 s', ''].join(NL)
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO(prog, 99), segundos: 90, fase: 'esperando', aviso: 'esperando: nemotron pidió esperar 44 s por cuota · quedan 30 s' }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: 'paso 2 · write /x/y · 1 s · bloqueado: fuera de la carpeta' })).toBeDefined()
  expect(await ui.findAll({ type: 'Text', text: /esperando: nemotron pidió esperar 44 s por cuota/ })).toHaveLength(1)
  expect(await ui.find({ type: 'Text', text: /sin novedades/ })).toBeUndefined()
  await ui.unmount()
})

test('MP3 la carpeta ocupada sale como «esperando: …» y no se cuelga', async ($, on) => {
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO('esperando: opencode está trabajando en esta carpeta\n', 50), segundos: 8, fase: 'esperando', aviso: 'esperando: opencode está trabajando en esta carpeta' }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.findAll({ type: 'Text', text: /esperando: opencode está trabajando en esta carpeta/ })).toHaveLength(1)
  expect(await ui.find({ type: 'Text', text: 'trabajando · 8 s' })).toBeDefined()
  await ui.unmount()
})

test('MP3 sin novedades desde hace minutos la pestaña dice qué puede pasar y qué hacer; con pocos segundos no dice nada', async ($, on) => {
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO('paso 1 · read a.py · 2 s\n', 24), segundos: 250, sin_novedad_s: 200 }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /sin novedades desde hace 3 min 20 s/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: 'sin novedades desde hace 3 min 20 s · /freebuff nuevo si no avanza' })).toBeDefined()
  await ui.unmount()
})

test('MP3 con pocos segundos sin novedad no hay aviso de inactividad', async ($, on) => {
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO('paso 1 · read a.py · 2 s\n', 24), segundos: 50, sin_novedad_s: 30 }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /sin novedades/ })).toBeUndefined()
  await ui.unmount()
})

test('MP3 leve (a): «/opencode <texto>» con opencode ocupado no pierde el texto del campo', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO })
  on('command.run', () => ({ text: 'opencode sigue con el mensaje anterior; espera a que acabe' }) as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/opencode haz algo largo')
  const intermedio = await valorCampo(ui)
  expect(intermedio).not.toBe('/opencode haz algo largo')
  await m.reloj.advance(300)
  expect(await valorCampo(ui)).toBe('/opencode haz algo largo')
  expect(await ui.find({ type: 'Text', text: /opencode sigue con el mensaje anterior/ })).toBeDefined()
  await ui.unmount()
})

test('MP3 leve (a): «/opencode <texto>» que sale bien vacía el campo; una orden suya (estado) también', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO })
  let respuesta = '→ mensaje 1 enviado'
  on('command.run', () => ({ text: respuesta }) as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/opencode haz algo')
  await m.reloj.advance(300)
  expect(await valorCampo(ui)).toBe('')
  respuesta = 'pestaña: carpeta C:/x · 1 mensaje · último: hecho'
  await escribirYEnviar(ui, '/opencode estado')
  await m.reloj.advance(300)
  expect(await valorCampo(ui)).toBe('')
  await ui.unmount()
})

test('MP3 leve (b): la nota del otro motor sale de la pestaña al teclear y, si no, a los 20 s', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO })
  on('command.run', () => ({ text: 'apagado: los agentes salen como siempre.' }) as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/opencode estado')
  expect(await ui.find({ type: 'Text', text: 'opencode: apagado: los agentes salen como siempre.' })).toBeDefined()
  await ui.input({ key: 'campo', text: 'otra cosa', kind: 'change' } as never)
  expect(await ui.find({ type: 'Text', text: /opencode: apagado/ })).toBeUndefined()
  await escribirYEnviar(ui, '/opencode estado')
  expect(await ui.find({ type: 'Text', text: /opencode: apagado/ })).toBeDefined()
  await m.reloj.advance(21_000)
  expect(await ui.find({ type: 'Text', text: /opencode: apagado/ })).toBeUndefined()
  await ui.unmount()
})

test('MP3 leve (b): la nota del otro motor sale al mandar un mensaje a este', async ($, on) => {
  montar(on, { estado: ESTADO_UNO })
  on('command.run', () => ({ text: 'apagado: los agentes salen como siempre.' }) as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, '/opencode estado')
  expect(await ui.find({ type: 'Text', text: /opencode: apagado/ })).toBeDefined()
  await escribirYEnviar(ui, 'crea otro.py')
  expect(await ui.find({ type: 'Text', text: /opencode: apagado/ })).toBeUndefined()
  await ui.unmount()
})

test('MP3 la respuesta sale en la pestaña en la vuelta siguiente a que el motor acaba (sondeo ≤ 1,5 s)', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, seguir: [TRABAJANDO('', 0), { ...HECHO, final: 'LA RESPUESTA ENTERA' }] })
  await cmd($ as never, 'crea saludo_fb.py')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await m.reloj.advance(1500)
  expect(await ui.find({ type: 'Text', text: 'LA RESPUESTA ENTERA' })).toBeUndefined()
  await m.reloj.advance(1500)
  expect(await ui.find({ type: 'Text', text: 'LA RESPUESTA ENTERA' })).toBeDefined()
  await ui.unmount()
})

test('MP3 fb.py: la cola de freebuff, la espera por cuota y lo simulado salen tal cual, con la hora delante', async ($, on) => {
  const prog = [
    '10:00:01 paso 1 · escribir saludo_fb.py · 4 s',
    '10:00:05 esperando: Nemotron 3.5 Lightning en la cola de freebuff (puesto #3) · quedan 40 s',
    '10:00:20 esperando: Nemotron 3.5 Lightning pidió esperar 44 s por cuota · quedan 30 s',
    '10:00:30 simulado: Nemotron 3.5 Lightning devolvió 429',
    '',
  ].join(NL)
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO(prog, 200), segundos: 40, fase: 'esperando', aviso: 'esperando: Nemotron 3.5 Lightning pidió esperar 44 s por cuota · quedan 30 s' }] })
  const ui = await $.ui.mount({ ...PANE, props: { ...PANE.props, bodyColumns: 120 }, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: '10:00:01 paso 1 · escribir saludo_fb.py · 4 s' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /\(puesto #3\) · quedan 40 s/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: '10:00:30 simulado: Nemotron 3.5 Lightning devolvió 429' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /sin novedades/ })).toBeUndefined()
  await ui.unmount()
})

test('MP3 fb.py: cerrando no cuenta como inactividad y «terminó en» del progreso no se repite', async ($, on) => {
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO('10:00:01 paso 1 · x · 2 s\n', 20), segundos: 400, sin_novedad_s: 300, fase: 'cerrando' }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /sin novedades/ })).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: 'trabajando · 6 min 40 s' })).toBeDefined()
  await ui.unmount()
})

test('MP3 fb.py: la línea de progreso «HH:MM:SS terminó en …» ya trae el total y no se duplica', async ($, on) => {
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...HECHO, progreso: '10:00:01 paso 1 · x · 2 s\n10:01:43 terminó en 1 min 42 s\n', segundos: 102 }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.findAll({ type: 'Text', text: /terminó en 1 min 42 s/ })).toHaveLength(1)
  await ui.unmount()
})
// ---------------------------------------------------------------------------- F2-F4: desplazar, cola, tiempo vivo

const MUCHOS = (k: number) =>
  Array.from({ length: k }, (_, i) => ({
    n: i + 1,
    texto: `encargo número ${i + 1}`,
    estado: 'hecho',
    trabajo_id: `t${i}`,
    final: `${'respuesta larga '.repeat(20)} FIN-DE-${i + 1}`,
    archivos_cambiados: [],
  }))

test('F2 una conversación larga se pinta ENTERA (sin «… líneas antes»): la rueda y las teclas del Pane la recorren', async ($, on) => {
  montar(on, { estado: { ...ESTADO_UNO, activo: false, mensajes: MUCHOS(60) } })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /^… \(\d+ líneas antes\)$/ })).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: 'encargo número 1' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /FIN-DE-1$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /FIN-DE-60/ })).toBeDefined()
  expect(await ui.find({ type: 'Input', key: 'campo' })).toBeDefined()
  expect(await ui.find({ type: 'Button', text: 'Cerrar' })).toBeDefined()
  await ui.unmount()
})

test('F2 una respuesta de 150 líneas sale con todas sus líneas', async ($, on) => {
  const final = Array.from({ length: 150 }, (_, i) => `fila ${i + 1} del ranking`).join(NL)
  montar(on, { estado: estadoCon([{ n: 1, texto: 'ranking', estado: 'hecho', trabajo_id: 't0', final, archivos_cambiados: [] }]) })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  for (const k of [1, 2, 60, 111, 149, 150]) expect(await ui.find({ type: 'Text', text: `fila ${k} del ranking` })).toBeDefined()
  await ui.unmount()
})

test('F2 la ventana está «al final» si el árbol cabe o si la persona no ha subido; subida, no', () => {
  expect(ventanaAlFinal(0, 30, 20)).toBe(true) // cabe entero
  expect(ventanaAlFinal(273, 30, 303)).toBe(true) // al final
  expect(ventanaAlFinal(272, 30, 303)).toBe(true) // a una fila del final
  expect(ventanaAlFinal(0, 30, 303)).toBe(false) // arriba del todo: la persona subió
  expect(ventanaAlFinal(100, 30, 303)).toBe(false)
  expect(ventanaAlFinal(Number.NaN, 30, 303)).toBe(true) // sin dato: se sigue pegando
})

test('F2 abrir, enviar y seguir un trabajo funciona aunque el motor no atienda ui.scroll (pegar al final es de mejor esfuerzo)', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, seguir: [TRABAJANDO('paso 1 · a · 1 s\n', 20), TRABAJANDO('paso 2 · b · 2 s\n', 40), HECHO] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await cmd($ as never, 'crea saludo_fb.py')).toBe('→ mensaje enviado')
  await m.reloj.advance(1500)
  await m.reloj.advance(1500)
  await m.reloj.advance(1500)
  expect(m.logs).toHaveLength(1)
  await ui.unmount()
})

test('A4 al pasar la pestaña de no verse a verse ($.ui.panes), se llama a $.ui.scroll to end; mientras se ve, no', async () => {
  let vista = false
  let tick: () => Promise<unknown> = async () => undefined
  const scrolls: Array<{ in?: string; to?: string }> = []
  const falso = {
    clock: {
      every: (_ms: number, f: () => Promise<unknown>) => {
        tick = f

        return { cancel: () => undefined }
      },
    },
    ui: {
      panes: async () => [{ id: PANE_ID, title: 'x', isShown: vista, isFocused: vista, isPlaced: true }],
      scroll: async (a: { in?: string; to?: string }) => {
        scrolls.push(a)

        return {}
      },
    },
  }
  vigilarPestana(falso as never)
  await tick() // oculta: no pega
  expect(scrolls).toHaveLength(0)
  vista = true
  await tick() // pasa a verse: pega al final
  expect(scrolls).toHaveLength(1)
  expect(scrolls[0]).toMatchObject({ in: PANE_ID, to: 'end' })
  await tick()
  await tick() // sigue a la vista: si la persona subió, no se la baja
  expect(scrolls).toHaveLength(1)
  vista = false
  await tick()
  vista = true
  await tick() // vuelve a la vista (pulsando su título)
  expect(scrolls).toHaveLength(2)
})

test('A3 al volver a la pestaña (recibe el foco) se pega al final, y no mientras sigue con el foco', async ($, on) => {
  expect(alVolver(false, true)).toBe(true) // sin foco -> con foco: pegar
  expect(alVolver(true, true)).toBe(false) // sigue con foco: si la persona subió, no se la baja
  expect(alVolver(true, false)).toBe(false)
  expect(alVolver(false, false)).toBe(false)
  montar(on, { estado: ESTADO_UNO, seguir: [] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await ui.unmount()
  const ui2 = await $.ui.mount({ ...PANE, props: { ...PANE.props, isFocused: true }, surface: 'terminal' })
  await ui2.unmount()
})

test('F3 una orden con el motor ocupado se encola: la pestaña dice «en cola: …»', async ($, on) => {
  montar(on, { estado: ESTADO_UNO, enviar: { ok: true, en_cola: true, n: 2, posicion: 1 }, estadoTrasEnviar: { ...ESTADO_UNO, mensajes: [...ESTADO_UNO.mensajes, { n: 2, texto: 'segunda orden larga larga', estado: 'en_cola', archivos_cambiados: [] }] } })
  const texto = await cmd($ as never, 'segunda orden larga larga')
  expect(texto).toBe('→ mensaje enviado')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: 'en cola: segunda orden larga larga' })).toBeDefined()
  await ui.unmount()
})

test('F3 encolar desde el campo vacía el campo y no deja avisos de «sigue con el mensaje anterior»', async ($, on) => {
  montar(on, { estado: ESTADO_UNO, enviar: { ok: true, en_cola: true, n: 2, posicion: 1 } })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await escribirYEnviar(ui, 'otra cosa')
  expect(await valorCampo(ui)).toBe('')
  expect(await ui.find({ type: 'Text', text: /sigue con el mensaje anterior/ })).toBeUndefined()
  await ui.unmount()
})

test('F3 cuando acaba el trabajo y consola.py lanza el siguiente, el seguimiento sigue con él: dos líneas de chat y las dos respuestas', async ($, on) => {
  const m = montar(on, {
    estado: { ...ESTADO_UNO, mensajes: [...ESTADO_UNO.mensajes, { n: 2, texto: 'la segunda', estado: 'en_cola', archivos_cambiados: [] }] },
    seguir: [
      { ...HECHO, final: 'RESPUESTA UNO', segundos: 5, siguiente: 't2', linea_chat: 'freebuff terminó en 5 s · RESPUESTA UNO · entera en la pestaña' },
      { ...HECHO, trabajo_id: 't2', final: 'RESPUESTA DOS', segundos: 7, linea_chat: 'freebuff terminó en 7 s · RESPUESTA DOS · entera en la pestaña' },
    ],
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  await m.reloj.advance(1500)
  expect(m.logs).toEqual(['terminó en 5 s · RESPUESTA UNO · entera en la pestaña'])
  await m.reloj.advance(1500)
  expect(m.logs).toEqual(['terminó en 5 s · RESPUESTA UNO · entera en la pestaña', 'terminó en 7 s · RESPUESTA DOS · entera en la pestaña'])
  expect(valorDe(m.de('seguir').at(-1)!.argv, '--desde')).toBe('0')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: 'RESPUESTA UNO' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: 'RESPUESTA DOS' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^en cola:/ })).toBeUndefined()
  const cuantas = m.de('seguir').length
  await m.reloj.advance(10_000)
  expect(m.de('seguir')).toHaveLength(cuantas) // sin siguiente, el reloj se para
  await ui.unmount()
})

test('F3 «cerrar» quita de la pestaña lo que seguía en cola', async ($, on) => {
  montar(on, { estado: { ...ESTADO_UNO, mensajes: [...ESTADO_UNO.mensajes, { n: 2, texto: 'la segunda', estado: 'en_cola', archivos_cambiados: [] }] } })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  await cmd($ as never, 'cerrar')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /^en cola:/ })).toBeUndefined()
  await ui.unmount()
})

test('F4 el tiempo en vivo sigue corriendo aunque el motor repita el mismo número: se redibuja cada vuelta', async ($, on) => {
  const m = await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO('', 0), segundos: 9 }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: 'trabajando · 9 s' })).toBeDefined()
  await m.reloj.advance(3000)
  expect(await ui.find({ type: 'Text', text: 'trabajando · 9 s' })).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: 'trabajando · 12 s' })).toBeDefined()
  await m.reloj.advance(30_000)
  expect(await ui.find({ type: 'Text', text: 'trabajando · 42 s' })).toBeDefined()
  await ui.unmount()
})

test('F4 cada vuelta del seguimiento pide redibujar la pestaña', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO('', 0), segundos: 9 }] })
  let redibujos = 0
  on('ui.invalidate', () => {
    redibujos++

    return { value: undefined } as never
  })
  await cmd($ as never, 'crea saludo_fb.py')
  await m.reloj.advance(6000)
  expect(redibujos).toBeGreaterThanOrEqual(3)
})

// ---------------------------------------------------------------------------- F11 arranque: el comando y el Intro vuelven al momento

const puerta = () => {
  let abrir: () => void = () => undefined
  const p = new Promise<void>(r => {
    abrir = r
  })

  return { p, abrir }
}

test('F11 el comando vuelve sin esperar a consola.py: el envío va aparte y la pestaña se entera al acabar', async ($, on) => {
  const { p, abrir } = puerta()
  const m = montar(on, { estado: ESTADO_UNO, retrasoEnviar: p })
  const texto = String(((await $.command.run({ command: 'freebuff', args: 'crea saludo_fb.py' } as never)) as { text?: string }).text ?? '')
  expect(texto).toBe('→ mensaje enviado') // consola.py aún no contestó
  await esperarEnvios()
  expect(m.de('enviar')).toHaveLength(1)
  expect(m.de('estado')).toHaveLength(0) // y sigue esperándola
  expect(m.abiertos).toHaveLength(1) // la pestaña ya está abierta
  abrir()
  await esperarEnvios()
  expect(m.de('estado').length).toBeGreaterThan(0) // luego pone la pestaña al día
})

test('F11 el Intro del campo vuelve al momento: el campo queda vacío aunque consola.py tarde', async ($, on) => {
  const { p, abrir } = puerta()
  const m = montar(on, { estado: ESTADO_UNO, retrasoEnviar: p })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await ui.input({ key: 'campo', text: 'crea otro.py', kind: 'change' } as never)
  await ui.input({ key: 'campo', text: 'crea otro.py' } as never) // sin esperar los envíos
  expect(await valorCampo(ui)).toBe('')
  await esperarEnvios()
  expect(m.de('enviar')).toHaveLength(1)
  abrir()
  await esperarEnvios()
  expect(await valorCampo(ui)).toBe('')
  await ui.unmount()
})

test('F11 si el envío del campo falla después, el texto vuelve al campo', async ($, on) => {
  const { p, abrir } = puerta()
  const m = montar(on, { estado: ESTADO_UNO, enviar: { ok: false, error: 'no existe la carpeta C:/borrada' }, retrasoEnviar: p })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await ui.input({ key: 'campo', text: 'arregla el título', kind: 'change' } as never)
  await ui.input({ key: 'campo', text: 'arregla el título' } as never)
  abrir()
  await esperarEnvios()
  await m.reloj.advance(300)
  expect(await valorCampo(ui)).toBe('arregla el título')
  expect(await ui.find({ type: 'Text', text: /no existe la carpeta C:\/borrada/ })).toBeDefined()
  await ui.unmount()
})

test('F11 dos mensajes seguidos salen a consola.py en el orden en que se escribieron', async ($, on) => {
  const { p, abrir } = puerta()
  const m = montar(on, { estado: ESTADO_UNO, retrasoEnviar: p })
  await $.command.run({ command: 'freebuff', args: 'primero' } as never)
  await $.command.run({ command: 'freebuff', args: 'segundo' } as never)
  abrir()
  await esperarEnvios()
  expect(m.de('enviar').map(l => textoDe(l.argv))).toEqual(['primero', 'segundo'])
})

test('F7 un único formato de tiempo: «16 s», «1 min 42 s», «1 h 2 min»', () => {
  expect([0, 16, 59, 60, 102, 3600, 3725].map(duracion)).toEqual(['0 s', '16 s', '59 s', '1 min', '1 min 42 s', '1 h', '1 h 2 min'])
})

test('F5 la espera por la carpeta ocupada explica qué pasa y qué hacer', async ($, on) => {
  const AV = 'esperando: opencode está trabajando en esta carpeta · se manda solo cuando acabe · `cerrar` lo cancela'
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO(`${AV}\n`, 80), segundos: 8, fase: 'esperando', aviso: AV }] })
  const ui = await $.ui.mount({ ...PANE, props: { ...PANE.props, bodyColumns: 140 }, surface: 'terminal' })
  expect(await ui.findAll({ type: 'Text', text: AV })).toHaveLength(1)
  await ui.unmount()
})

test('P1 la carpeta está arriba (⌂ + ruta) y la línea de estado, justo encima del campo, lleva las dos últimas carpetas (el Pane desplaza todo el árbol)', async ($, on) => {
  const RUTA = String.raw`__HOME__\proyectos\x`
  montar(on, { estado: { ...ESTADO_UNO, cwd: RUTA, activo: false, mensajes: MUCHOS(40) } })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await arrancar($ as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const todos = await textosDe(ui)
  expect(todos.slice(0, 2)).toEqual(['⌂ ', RUTA])
  expect(todos.slice(-4)).toEqual(['● ', 'listo', '⌂ ', String.raw`proyectos\x`]) // la última fila antes del campo
  await ui.unmount()
})

test('P2 la carpeta ocupada dice «carpeta ocupada: …» sin prefijo de «esperando:» y explica qué hacer', async ($, on) => {
  const AV = 'carpeta ocupada: opencode está trabajando en esta carpeta · se manda solo cuando acabe · `cerrar` lo cancela'
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO(`${AV}\n`, 80), segundos: 8, fase: 'esperando', aviso: AV }] })
  const ui = await $.ui.mount({ ...PANE, props: { ...PANE.props, bodyColumns: 140 }, surface: 'terminal' })
  expect(await ui.findAll({ type: 'Text', text: AV })).toHaveLength(1)
  expect(await ui.find({ type: 'Text', text: /esperando: carpeta ocupada/ })).toBeUndefined()
  await ui.unmount()
})

// ---------------------------------------------------------------------------- rediseño: glifos, resumen, pasos, estado y animación

const ACENTO = 'merged'
const SPIN = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'
const BARRA = String.fromCharCode(92)

/** Props de un Text de la pestaña (el primero con ese texto). */
const propsDe = async (ui: { find: (x: never) => Promise<{ props: Record<string, unknown> } | undefined> }, text: string | RegExp): Promise<Record<string, unknown> | undefined> =>
  (await ui.find({ type: 'Text', text } as never))?.props

test('R1 cada mensaje: › en el color de acento como Text aparte y el texto en negrita, sin «tú: »', async ($, on) => {
  montar(on, { estado: estadoCon([{ n: 1, texto: 'hola mundo', estado: 'hecho', trabajo_id: 't0', final: 'ok', archivos_cambiados: [] }]) })
  await cmd($ as never, '')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const flecha = await propsDe(ui, '› ')
  expect(flecha?.color).toBe(ACENTO)
  expect(flecha?.bold).not.toBe(true) // sin el efecto de «recién enviado»
  expect((await propsDe(ui, 'hola mundo'))?.bold).toBe(true)
  expect(await ui.find({ type: 'Text', text: /tú:/ })).toBeUndefined()
  await ui.unmount()
})

test('R2 el resumen de un mensaje hecho: ✓ en success, «terminó en X» y los archivos con nombres cortos, máximo 3 y «+n»', async ($, on) => {
  const archivos = ['src/a.py', `C:${BARRA}p${BARRA}b.py`, 'c.py', 'd.py', 'e.py']
  montar(on, { estado: estadoCon([{ n: 1, texto: 'haz x', estado: 'hecho', trabajo_id: 't0', final: 'LISTO', segundos: 102, archivos_cambiados: archivos }]) })
  await cmd($ as never, '')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await propsDe(ui, /^ {2}✓ $/))?.color).toBe('success')
  expect(await ui.find({ type: 'Text', text: 'terminó en 1 min 42 s' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: ' · ' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: 'a.py, b.py, c.py +2' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /archivos cambiados/ })).toBeUndefined()
  // la respuesta va debajo, en texto normal
  expect((await propsDe(ui, 'LISTO'))?.dimColor).not.toBe(true)
  await ui.unmount()
})

test('R2 un mensaje que paró lleva ■ en warning y «paró tras X»; uno con error, ✗ en error', async ($, on) => {
  montar(on, {
    estado: estadoCon([
      { n: 1, texto: 'a', estado: 'parado', trabajo_id: 't1', final: 'cortado', segundos: 61, archivos_cambiados: [] },
      { n: 2, texto: 'b', estado: 'fallo', trabajo_id: 't2', final: 'roto', segundos: 5, archivos_cambiados: [] },
    ]),
  })
  await cmd($ as never, '')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await propsDe(ui, /^ {2}■ $/))?.color).toBe('warning')
  expect((await propsDe(ui, /^ {2}✗ $/))?.color).toBe('error')
  expect(await ui.find({ type: 'Text', text: 'paró tras 1 min 1 s' })).toBeDefined()
  await ui.unmount()
})

const SEIS = ['uno', 'dos', 'tres', 'cuatro', 'cinco', 'seis'].join(NL) + NL

test('R3 trabajando solo se ven las 4 últimas líneas de progreso, con el gutter │ tenue; «ver pasos» las enseña todas', async ($, on) => {
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO(SEIS, 99), segundos: 8 }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  for (const l of ['uno', 'dos']) expect(await ui.find({ type: 'Text', text: l })).toBeUndefined()
  for (const l of ['tres', 'cuatro', 'cinco', 'seis']) expect((await propsDe(ui, l))?.dimColor).toBe(true)
  expect(await ui.findAll({ type: 'Text', text: /^ {2}│ $/ })).toHaveLength(4)
  await ui.press({ key: 'ver-pasos' })
  for (const l of ['uno', 'dos', 'tres', 'cuatro', 'cinco', 'seis']) expect(await ui.find({ type: 'Text', text: l })).toBeDefined()
  await ui.unmount()
})

test('R3 al terminar con respuesta los pasos se ocultan; sin respuesta ni aviso se ven los 4 últimos; «ver pasos» lo enseña todo y vuelve a ocultar', async ($, on) => {
  // con respuesta: ocultos
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...HECHO, progreso: SEIS, final: 'LA RESPUESTA' }] })
  let ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: 'seis' })).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: 'LA RESPUESTA' })).toBeDefined()
  expect(await ui.find({ type: 'Button', text: 'ver pasos' })).toBeDefined()
  await ui.press({ key: 'ver-pasos' })
  expect(await ui.find({ type: 'Text', text: 'uno' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: 'seis' })).toBeDefined()
  expect(await ui.find({ type: 'Button', text: 'ocultar pasos' })).toBeDefined()
  await ui.press({ key: 'ver-pasos' })
  expect(await ui.find({ type: 'Text', text: 'uno' })).toBeUndefined()
  expect(await ui.find({ type: 'Button', text: 'ver pasos' })).toBeDefined()
  await ui.unmount()
})

test('R3 al terminar sin respuesta ni aviso se ven las 4 últimas líneas de progreso', async ($, on) => {
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...HECHO, progreso: SEIS, final: '', archivos_cambiados: [] }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: 'dos' })).toBeUndefined()
  for (const l of ['tres', 'cuatro', 'cinco', 'seis']) expect(await ui.find({ type: 'Text', text: l })).toBeDefined()
  await ui.unmount()
})

test('R4 el aviso de inactividad sale con ⚠ y todo en warning', async ($, on) => {
  await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO('paso 1 · read a.py · 2 s\n', 24), segundos: 250, sin_novedad_s: 200 }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await propsDe(ui, /^ {2}⚠ $/))?.color).toBe('warning')
  expect((await propsDe(ui, /^sin novedades desde hace 3 min 20 s/))?.color).toBe('warning')
  await ui.unmount()
})

test('R5 «en cola» lleva ◷ y las notas ·, todo tenue', async ($, on) => {
  const nota = { n: null, texto: 'carpeta cambiada a C:/z', estado: 'nota', trabajo_id: null, archivos_cambiados: [] }
  montar(on, { estado: { ...ESTADO_UNO, mensajes: [...ESTADO_UNO.mensajes, { n: 2, texto: 'otro encargo', estado: 'en_cola', archivos_cambiados: [] }, nota] } })
  await cmd($ as never, '')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await propsDe(ui, /^ {2}◷ $/))?.dimColor).toBe(true)
  expect((await propsDe(ui, 'en cola: otro encargo'))?.dimColor).toBe(true)
  expect((await propsDe(ui, /^ {2}· $/))?.dimColor).toBe(true)
  expect((await propsDe(ui, /^carpeta cambiada a C:\/z$/))?.dimColor).toBe(true)
  await ui.unmount()
})

test('R6 la línea de estado de abajo: trabajando = spinner en acento + «trabajando · X»; sin trabajo = ● tenue + «listo»; a la derecha ⌂ y las 2 últimas carpetas', async ($, on) => {
  const ruta = `C:${BARRA}Users${BARRA}__USUARIO__${BARRA}proyectos${BARRA}x`
  const m = montar(on, { estado: { ...ESTADO_UNO, cwd: ruta }, seguir: [{ ...TRABAJANDO('', 0), segundos: 9 }] })
  await cmd($ as never, 'crea saludo_oc.py')
  await m.reloj.advance(1500)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const t = await textosDe(ui)
  expect(SPIN.includes(String(t.at(-4)).trim())).toBe(true)
  expect(t.slice(-3)).toEqual(['trabajando · 9 s', '⌂ ', `proyectos${BARRA}x`])
  const spin = (await ui.findAll({ type: 'Text' })).at(-4)
  expect(spin?.props.color).toBe(ACENTO)
  await ui.unmount()
})

test('R6 sin trabajo: ● tenue y «listo»; la carpeta de la derecha recorta por la izquierda si no cabe', async ($, on) => {
  montar(on, { estado: { ...ESTADO_VACIO, cwd: '__HOME__/proyectos/un-nombre-de-proyecto-larguisimo-y-raro' } })
  await cmd($ as never, '')
  const ui = await $.ui.mount({ ...PANE, props: { ...PANE.props, bodyColumns: 40 }, surface: 'terminal' })
  const t = await textosDe(ui)
  expect(t.slice(-4, -2)).toEqual(['● ', 'listo'])
  expect((await propsDe(ui, 'listo'))?.dimColor).toBe(true)
  expect(t.at(-2)).toBe('⌂ ')
  const carpeta = String(t.at(-1))
  expect(carpeta.startsWith('…')).toBe(true)
  expect(carpeta.endsWith('larguisimo-y-raro')).toBe(true)
  expect(carpeta.length).toBeLessThanOrEqual(39 - 7 - 3) // ancho útil, menos «● listo», el ⌂ y un hueco
  await ui.unmount()
})

test('R7 el › de un mensaje recién enviado sale en negrita de acento menos de 1,5 s', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO('', 0), segundos: 1 }] })
  await cmd($ as never, 'crea saludo_oc.py')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await propsDe(ui, '› '))?.bold).toBe(true)
  expect((await propsDe(ui, '› '))?.color).toBe(ACENTO)
  await m.reloj.advance(1600)
  expect((await propsDe(ui, '› '))?.bold).not.toBe(true)
  await ui.unmount()
})

test('R7 el ✓ de un mensaje recién terminado sale en negrita menos de 2 s y luego se atenúa', async ($, on) => {
  const m = await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...HECHO, segundos: 102 }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await propsDe(ui, /^ {2}✓ $/))?.bold).toBe(true)
  await m.reloj.advance(2100)
  expect((await propsDe(ui, /^ {2}✓ $/))?.bold).not.toBe(true)
  expect((await propsDe(ui, /^ {2}✓ $/))?.color).toBe('success')
  await ui.unmount()
})

test('R7 el spinner cambia de cuadro al avanzar el reloj', async ($, on) => {
  const m = await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO('', 0), segundos: 9 }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const cuadro = async () => String((await textosDe(ui)).at(-4)).trim()
  const antes = await cuadro()
  await m.reloj.advance(90)
  const despues = await cuadro()
  expect(SPIN.includes(antes) && SPIN.includes(despues)).toBe(true)
  expect(despues).not.toBe(antes)
  await ui.unmount()
})

test('R7 el cometa ━ de la regla de abajo solo aparece con trabajo, y avanza', async ($, on) => {
  const m = await montado($, on, { estado: ESTADO_UNO, seguir: [{ ...TRABAJANDO('', 0), segundos: 9 }] })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await propsDe(ui, /^━{1,8}$/))?.color).toBe(ACENTO)
  const antes = async () => (await textosDe(ui)).findIndex(t => /^━+$/.test(t))
  const i = await antes()
  const largoAntes = String((await textosDe(ui))[i - 1]).length
  await m.reloj.advance(45)
  const t = await textosDe(ui)
  expect(String(t[(await antes()) - 1]).length).toBe(largoAntes + 1) // se corrió una celda
  await ui.unmount()
})

test('R7 sin trabajo no hay cometa y todas las reglas son tenues', async ($, on) => {
  montar(on, { estado: estadoCon([{ n: 1, texto: 'a', estado: 'hecho', trabajo_id: 't0', final: 'ok', archivos_cambiados: [] }]) })
  await cmd($ as never, '')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await textosDe(ui)).some(t => t.includes('━'))).toBe(false)
  const reglas = await ui.findAll({ type: 'Text', text: /^─+$/ })
  expect(reglas).toHaveLength(2)
  expect(reglas.every(r => r.props.dimColor === true)).toBe(true)
  await ui.unmount()
})

test('R7 el latido solo corre mientras hay algo que mover: gira con trabajo, se apaga 2 s después de terminar y en reposo no gasta', async ($, on) => {
  const m = montar(on, { estado: ESTADO_UNO, seguir: [TRABAJANDO('', 0), TRABAJANDO('', 0), HECHO] })
  let redibujos = 0
  on('ui.invalidate', () => {
    redibujos++

    return { value: undefined } as never
  })
  await cmd($ as never, 'crea saludo_oc.py')
  await m.reloj.advance(900) // trabajando: un redibujo por cuadro (cada 90 ms)
  expect(redibujos).toBeGreaterThanOrEqual(9)
  await m.reloj.advance(600) // primer sondeo
  await m.reloj.advance(1500) // segundo sondeo
  await m.reloj.advance(1500) // acaba
  await m.reloj.advance(2500) // pasado el margen de 2 s
  const parado = redibujos
  await m.reloj.advance(10_000)
  expect(redibujos).toBe(parado)
})

test('R7 en reposo (pestaña abierta sin trabajo) el latido se apaga solo y no redibuja', async ($, on) => {
  const m = montar(on, { estado: estadoCon([{ n: 1, texto: 'a', estado: 'hecho', trabajo_id: 't0', final: 'ok', archivos_cambiados: [] }]) })
  let redibujos = 0
  on('ui.invalidate', () => {
    redibujos++

    return { value: undefined } as never
  })
  await cmd($ as never, '')
  await m.reloj.advance(3000)
  const parado = redibujos
  await m.reloj.advance(10_000)
  expect(redibujos).toBe(parado)
})

test('R8 «ver pasos» es un botón junto a Cerrar con key ver-pasos', async ($, on) => {
  montar(on, { estado: ESTADO_VACIO })
  await cmd($ as never, '')
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Button', key: 'ver-pasos' })).toBeDefined()
  expect(await ui.find({ type: 'Button', text: 'Cerrar' })).toBeDefined()
  await ui.unmount()
})

type Nodo = { type?: string; props?: Record<string, unknown>; children?: (Nodo | string)[] }
const anchoDeNodo = (n: Nodo | string): number => {
  if (typeof n === 'string') return n.length
  const hijos = (n.children ?? []).filter(h => h !== null && h !== undefined && (h as unknown) !== false)
  if (n.type === 'Text') return hijos.map(h => (typeof h === 'string' ? h : '')).join('').length
  if (n.props?.flexDirection === 'row') return hijos.reduce((s: number, h) => s + anchoDeNodo(h), 0) + Number(n.props.columnGap ?? 0) * Math.max(0, hijos.length - 1)

  return Math.max(0, ...hijos.map(anchoDeNodo))
}

test('R9 cada fila de la pestaña cabe en una línea del ancho (nunca llena bodyColumns), con textos, rutas y avisos largos', async ($, on) => {
  const largo = 'palabra '.repeat(25).trim()
  const nota = { n: null, texto: `carpeta cambiada a C:/${'dir/'.repeat(20)}x`, estado: 'nota', trabajo_id: null, archivos_cambiados: [] }
  montar(on, {
    estado: {
      ...ESTADO_UNO,
      cwd: `__HOME__/${'proyectos/'.repeat(8)}x`,
      mensajes: [
        { n: 1, texto: largo, estado: 'hecho', trabajo_id: 't0', final: largo, aviso: largo, segundos: 4000, archivos_cambiados: ['a'.repeat(60) + '.py', 'b.py', 'c.py', 'd.py'] },
        { n: 2, texto: largo, estado: 'trabajando', trabajo_id: 't1', archivos_cambiados: [] },
        { n: 3, texto: largo, estado: 'en_cola', archivos_cambiados: [] },
        nota,
      ],
    },
    seguir: [{ ...TRABAJANDO(`${'x'.repeat(100)}${NL}${largo}${NL}`, 4), segundos: 400, sin_novedad_s: 300 }],
  })
  await cmd($ as never, '')
  const ui = await $.ui.mount({ ...PANE, props: { ...PANE.props, bodyColumns: 50 }, surface: 'terminal' })
  const raiz = (await ui.drawn()) as Nodo
  const filas = (raiz.children ?? []).filter((h): h is Nodo => typeof h !== 'string' && (h as unknown) !== null)
  expect(filas.length).toBeGreaterThan(10)
  for (const f of filas) {
    if (f.type === 'Input' || f.type === 'Button') continue
    expect(anchoDeNodo(f)).toBeLessThan(50)
  }
  await ui.unmount()
})
