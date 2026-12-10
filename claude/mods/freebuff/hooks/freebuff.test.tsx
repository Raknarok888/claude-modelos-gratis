import type { AgentSpawnInput, Register } from 'claude-code'
import { expect, mock, test } from 'claude-code/testing'

import { AJUSTES_JSON, AVISO_SIN_ROUTER, FB_PY, LINEA_ON, OPENCODE_JSON, POTENCIA_JSON, URL_ROUTER } from './register'

// Las operaciones del motor (http.fetch, process.run, fs.exists) se responden con { value }.
const ok = (texto: string) => ({ value: { status: 200, ok: true, headers: {}, text: texto } })
const salida = (stdout: string, exitCode = 0) => ({ value: { exitCode, stdout, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } })
const SALUD = JSON.stringify({ ok: true, app: 'modelos-libres', modo: 'libre', version: '0.2.0' })

const texto = (r: unknown): string => String((r as { text?: string }).text)

const arranque = (subagentType: string, model?: string, descripcion = 'Arreglar el bug', extra: Partial<AgentSpawnInput> = {}): AgentSpawnInput => ({
  tool_use_id: `tu-${subagentType}-${descripcion}-${model ?? 'x'}`,
  prompt: 'Haz esto entero, con test primero.',
  description: descripcion,
  subagentType,
  provider: { plugin: 'engine', tier: 'core' } as AgentSpawnInput['provider'],
  parentModel: 'claude-opus-5-5',
  background: true,
  fork: false,
  ...(model === undefined ? {} : { model }),
  ...extra,
})

type Visto = { tipo: string; model: string | undefined; prompt: string }

/**
 * El mundo de debajo: almacén, entorno (por el router o directo), reloj, el router (vivo o no) y lo que llega al motor:
 * cada agente lanzado, cada aviso bajo un agente y la línea de estado.
 */
const montar = (on: Parameters<typeof mock.env>[0], opciones: { router?: boolean; base?: string | null; guardado?: Record<string, unknown> } = {}) => {
  const { router = true, base = URL_ROUTER, guardado = {} } = opciones
  const vistos: Visto[] = []
  const avisos: { id: string; text: string | undefined }[] = []
  const estado: { linea: string | undefined } = { linea: undefined }
  on('agent.spawn', (_$, e) => {
    vistos.push({ tipo: e.subagentType, model: e.model, prompt: e.prompt })

    return { model: e.model ?? 'x', agentId: `ag-${vistos.length}` }
  })
  on('ui.notice', (_$, e) => {
    avisos.push({ id: e.tool_use_id, text: e.text })

    return { value: undefined }
  })
  on('ui.status', (_$, e) => {
    estado.linea = e.text

    return { value: undefined }
  })
  mock.store(on, guardado)
  mock.env(on, base === null ? {} : { ANTHROPIC_BASE_URL: base })
  mock.clock(on)
  on('http.fetch', () => {
    if (!router) throw new Error('conexión rechazada')

    return ok(SALUD) as never
  })

  return { vistos, avisos, estado }
}

// ---------------------------------------------------------------------------- /freebuff on|off|estado

test('/freebuff on enciende, lo guarda y pone la línea discreta; off la quita', async ($, on) => {
  const { estado } = montar(on)
  on('fs.exists', () => ({ value: false }))
  expect(texto(await $.command.run({ command: 'freebuff', args: 'on' } as never))).toContain('encendido')
  expect(estado.linea).toBe(LINEA_ON)
  expect(texto(await $.command.run({ command: 'freebuff', args: 'estado' } as never))).toContain('encendido')
  expect(texto(await $.command.run({ command: 'freebuff', args: 'off' } as never))).toContain('apagado')
  expect(estado.linea).toBeUndefined()
  expect(texto(await $.command.run({ command: 'freebuff', args: 'estado' } as never))).toContain('apagado')
})

test('al empezar la sesión, si quedó encendido, vuelve la línea «freebuff on»; apagado, ninguna', async ($, on) => {
  const { estado } = montar(on, { guardado: { encendido: true } })
  on('command.register', () => ({ value: { command: 'freebuff' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  expect(estado.linea).toBe(LINEA_ON)
})

test('apagado por defecto: sesión nueva sin línea de estado', async ($, on) => {
  const { estado } = montar(on)
  on('command.register', () => ({ value: { command: 'freebuff' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  expect(estado.linea).toBeUndefined()
})

test('/freebuff estado trae las horas de fb.py estado cuando existe', async ($, on) => {
  montar(on)
  const lanzadas: (readonly string[])[] = []
  // el motor puede pasar la ruta con barras de Windows: se compara normalizada
  on('fs.exists', (_$, e) => ({ value: e.path.replace(/\\/g, '/').toLowerCase() === FB_PY.toLowerCase() }))
  on('process.run', (_$, e) => {
    lanzadas.push(e.argv)

    return salida('quedan 3 h 20 min de freebuff hoy\n') as never
  })
  const r = texto(await $.command.run({ command: 'freebuff', args: 'estado' } as never))
  expect(r).toContain('apagado')
  expect(r).toContain('quedan 3 h 20 min')
  expect(r).toContain('0 agentes')
  expect(lanzadas[0]).toEqual(['python', FB_PY, 'estado'])
})

test('/freebuff estado sin fb.py lo dice y no se rompe', async ($, on) => {
  montar(on)
  on('fs.exists', () => ({ value: false }))
  const r = texto(await $.command.run({ command: 'freebuff', args: 'estado' } as never))
  expect(r).toContain('fb.py aún no existe')
})

test('/freebuff estado con fb.py que falla lo dice sin romperse', async ($, on) => {
  montar(on)
  on('fs.exists', () => ({ value: true }))
  on('process.run', () => salida('', 1) as never)
  const r = texto(await $.command.run({ command: 'freebuff', args: 'estado' } as never))
  expect(r).toContain('fb.py estado no contestó')
})

// Desde la consola lateral (T6) un texto que no es orden ya no explica el uso: es un mensaje para freebuff (ver consola.test.tsx).
// «on <resto>» es orden solo si el resto es un modelo de freebuff conocido; si no, es un mensaje (T20).
test('/freebuff con un texto que no es orden lo manda como mensaje al motor, no explica el uso; «on <modelo conocido>» sí es la orden', async ($, on) => {
  montar(on)
  on('fs.exists', () => ({ value: false }))
  expect(texto(await $.command.run({ command: 'freebuff', args: 'tal' } as never))).not.toContain('/freebuff on|off|auto|estado')
  expect(texto(await $.command.run({ command: 'freebuff', args: 'on algo' } as never))).not.toContain('Uso: /freebuff')
  const r = texto(await $.command.run({ command: 'freebuff', args: 'on nemotron 3.5 lightning' } as never))
  expect(r).toContain('encendido')
  expect(r).toContain('con Nemotron 3.5 Lightning')
})

// ---------------------------------------------------------------------------- reparto de agentes (agent.spawn)

test('encendido y con router: constructor pasa a freebuff en libre/rapido con el prompt entero, y estado lo cuenta', async ($, on) => {
  const { vistos, avisos } = montar(on, { guardado: { encendido: true } })
  on('fs.exists', () => ({ value: false }))
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  await $.agent.spawn(arranque('constructor'))
  expect(vistos).toEqual([
    { tipo: 'freebuff', model: 'libre/rapido', prompt: 'Haz esto entero, con test primero.' },
    { tipo: 'freebuff', model: 'libre/rapido', prompt: 'Haz esto entero, con test primero.' },
  ])
  expect(avisos).toEqual([])
  expect(texto(await $.command.run({ command: 'freebuff', args: 'estado' } as never))).toContain('2 agentes')
})

test('encendido sin router: el agente sigue como venía y se avisa una sola vez', async ($, on) => {
  const { vistos, avisos } = montar(on, { router: false, guardado: { encendido: true } })
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  await $.agent.spawn(arranque('constructor', 'claude-opus-5-5'))
  expect(vistos.map(v => [v.tipo, v.model])).toEqual([
    ['constructor', 'claude-sonnet-5-5'],
    ['constructor', 'claude-opus-5-5'],
  ])
  expect(avisos.filter(a => a.text !== undefined)).toEqual([{ id: 'tu-constructor-Arreglar el bug-claude-sonnet-5-5', text: AVISO_SIN_ROUTER }])
})

test('encendido con la sesión directa a Anthropic o por otra URL: sin cambio y aviso', async ($, on) => {
  const { vistos, avisos } = montar(on, { base: null, guardado: { encendido: true } })
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos.map(v => v.tipo)).toEqual(['constructor'])
  expect(avisos.length).toBe(1)
})

test('encendido con ANTHROPIC_BASE_URL ajena (no el router local): sin cambio', async ($, on) => {
  const { vistos } = montar(on, { base: 'https://api.anthropic.com', guardado: { encendido: true } })
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos.map(v => v.tipo)).toEqual(['constructor'])
})

test('localhost y barra final cuentan como el mismo router', async ($, on) => {
  const { vistos } = montar(on, { base: 'http://localhost:8795/', guardado: { encendido: true } })
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos.map(v => v.tipo)).toEqual(['freebuff'])
})

test('apagado: nada cambia y no se avisa', async ($, on) => {
  const { vistos, avisos } = montar(on)
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos).toEqual([{ tipo: 'constructor', model: 'claude-sonnet-5-5', prompt: 'Haz esto entero, con test primero.' }])
  expect(avisos).toEqual([])
})

test('encendido: fork, Plan, fable, el propio freebuff y los demás tipos quedan intactos', async ($, on) => {
  const { vistos, avisos } = montar(on, { guardado: { encendido: true } })
  const casos: [string, string | undefined, Partial<AgentSpawnInput>?][] = [
    ['constructor', 'claude-sonnet-5-5', { fork: true }],
    ['fork', undefined, { fork: true }],
    ['Plan', 'claude-opus-5-5'],
    ['constructor', 'fable'],
    ['constructor', 'claude-fable-5'],
    ['freebuff', 'libre/rapido'],
    ['Explore', 'claude-haiku-5-5'],
    ['revisor', 'claude-sonnet-5-5'],
    ['investigador', 'claude-sonnet-5-5'],
  ]
  for (const [tipo, modelo, extra] of casos) await $.agent.spawn(arranque(tipo, modelo, 'Arreglar el bug', extra))
  expect(vistos.map(v => [v.tipo, v.model])).toEqual(casos.map(c => [c[0], c[1]]))
  expect(avisos).toEqual([])
})

/** Un «cerebro» de mentira que anota la categoría de cada agente, como el de verdad, antes de que el mod mire. */
const cerebroFalso = {
  name: 'cerebro',
  tier: 'prepend' as const,
  register: (on: Parameters<Register>[0]) => {
    on('agent.spawn', async ($, e, next) => {
      await $.state.set({ plugin: 'cerebro', key: 'historial' } as const, [
        { quien: 'agente', modelo: 'sonnet', categoria: 'codigo', texto: 'Arreglar el bug' },
        { quien: 'agente', modelo: 'sonnet', categoria: 'codigo_largo', texto: 'Escribir el módulo entero' },
        { quien: 'agente', modelo: 'sonnet', categoria: 'investigar', texto: 'Buscar fuentes web' },
      ] as never)

      return next(e)
    })
  },
}

test('encendido: general-purpose de código (según cerebro) pasa a freebuff; el que no es de código, no', { plugins: [cerebroFalso] }, async ($, on) => {
  const { vistos } = montar(on, { guardado: { encendido: true } })
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', 'Arreglar el bug'))
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', 'Escribir el módulo entero'))
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', 'Buscar fuentes web'))
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', 'Algo sin categoría'))
  expect(vistos.map(v => v.tipo)).toEqual(['freebuff', 'freebuff', 'general-purpose', 'general-purpose'])
})

test('encendido sin cerebro: general-purpose no se toca', async ($, on) => {
  const { vistos } = montar(on, { guardado: { encendido: true } })
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', 'Arreglar el bug'))
  expect(vistos.map(v => v.tipo)).toEqual(['general-purpose'])
})

/** Otro mod (el modelos, por ejemplo) que corre antes y ya reescribió el agente a freebuff con su propio modelo. */
const reescritorPrevio = {
  name: 'otro',
  tier: 'prepend' as const,
  register: (on: Parameters<Register>[0]) => {
    on('agent.spawn', ($, e, next) => next({ ...e, subagentType: 'freebuff', model: 'libre/otro', prompt: `${e.prompt} [otro]` }))
  },
}

test('orden contrario: si otro mod ya lo mandó a freebuff, este hook no lo toca ni lo cuenta', { plugins: [reescritorPrevio] }, async ($, on) => {
  const { vistos, avisos } = montar(on, { guardado: { encendido: true } })
  on('fs.exists', () => ({ value: false }))
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos).toEqual([{ tipo: 'freebuff', model: 'libre/otro', prompt: 'Haz esto entero, con test primero. [otro]' }])
  expect(avisos).toEqual([])
  expect(texto(await $.command.run({ command: 'freebuff', args: 'estado' } as never))).toContain('0 agentes')
})

test('fb.py estado tiene al menos 100 s: espera hasta 90 s la pantalla de inicio de freebuff', async ($, on) => {
  montar(on)
  const plazos: (number | undefined)[] = []
  on('fs.exists', () => ({ value: true }))
  on('process.run', (_$, e) => {
    plazos.push(e.init?.timeoutMs)

    return salida('quedan 2 h\n') as never
  })
  await $.command.run({ command: 'freebuff', args: 'estado' } as never)
  expect(plazos.length).toBeGreaterThanOrEqual(1) // + la llamada a consola.py de la línea de la pestaña
  expect(plazos[0] ?? 0).toBeGreaterThanOrEqual(100_000)
})

test('si leer el entorno falla, el agente sigue como venía', async ($, on) => {
  const vistos: string[] = []
  on('agent.spawn', (_$, e) => {
    vistos.push(e.subagentType)

    return { model: e.model ?? 'x', agentId: 'ag-1' }
  })
  mock.store(on, { encendido: true })
  on('env.get', () => {
    throw new Error('sin entorno')
  })
  on('ui.notice', () => ({ value: undefined }))
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos).toEqual(['constructor'])
})

// ---------------------------------------------------------------------------- modo auto: el más potente gana

type Fila = { id: string; nota: number | null; estado: string }

/** La tabla de potencia real reducida: tres modelos de freebuff con sus notas de código y su precio en horas. */
const POTENCIA = JSON.stringify({
  modelos: {
    'glm53-nvidia': { notas: { 'codigo-agentes': 41.9 } },
    'fb:glm-5.3-flash': { notas: { 'codigo-agentes': 32.8 }, nombre_freebuff: 'GLM 5.3 Flash', multiplicador: 4 },
    'fb:deepseek-v4.1-flash': { notas: { 'codigo-agentes': 26.8 }, nombre_freebuff: 'DeepSeek V4.1 Flash', multiplicador: 3 },
    'fb:nemotron-3.5-lightning': { notas: { 'codigo-agentes': 0.5 }, nombre_freebuff: 'Nemotron 3.5 Lightning', multiplicador: 0 },
    'fb:glyph-cluster': { notas: { 'codigo-agentes': null }, nombre_freebuff: 'Glyph Cluster', multiplicador: 0 },
  },
})

/** Router vivo con su cadena de código, potencia.json y fb.py estado con las horas dadas. */
const montarAuto = (on: Parameters<typeof mock.env>[0], cadena: Fila[], horas: number | null, modo = 'auto') => {
  const vistos: Visto[] = []
  const llamadasFb: number[] = []
  on('agent.spawn', (_$, e) => {
    vistos.push({ tipo: e.subagentType, model: e.model, prompt: e.prompt })

    return { model: e.model ?? 'x', agentId: `ag-${vistos.length}` }
  })
  on('ui.notice', () => ({ value: undefined }))
  on('ui.status', () => ({ value: undefined }))
  mock.store(on, { modo })
  mock.env(on, { ANTHROPIC_BASE_URL: URL_ROUTER })
  mock.clock(on)
  on('http.fetch', (_$, e) => (e.url.endsWith('/_libre/estado') ? ok(JSON.stringify({ orden: 'potencia', cadena: { codigo: cadena } })) : ok(SALUD)) as never)
  on('fs.read', (_$, e) => {
    if (e.path.replaceAll('\\', '/').toLowerCase() !== POTENCIA_JSON.toLowerCase()) throw new Error('ruta inesperada')

    return { value: POTENCIA } as never
  })
  on('fs.exists', () => ({ value: false }))
  on('process.run', () => {
    llamadasFb.push(1)
    if (horas === null) throw new Error('fb.py no contesta')

    return salida(JSON.stringify({ horas_restantes: horas })) as never
  })

  return { vistos, llamadasFb }
}

test('auto: GLM-5.3 del router libre (41,9) gana a todo freebuff y el constructor sigue por el router', async ($, on) => {
  const { vistos } = montarAuto(on, [{ id: 'glm53-nvidia', nota: 41.9, estado: 'listo' }], 5)
  await $.agent.spawn(arranque('constructor'))
  expect(vistos).toEqual([{ tipo: 'constructor', model: undefined, prompt: 'Haz esto entero, con test primero.' }])
  expect(texto(await $.command.run({ command: 'freebuff', args: 'estado' } as never))).toContain('Último en auto: router')
})

test('auto: GLM-5.3 en cuarentena y el primer libre con 3,0 → freebuff con GLM 5.3 Flash (cabe en 5 h)', async ($, on) => {
  const { vistos } = montarAuto(on, [
    { id: 'glm53-nvidia', nota: 41.9, estado: 'cuarentena' },
    { id: 'beam-ollama', nota: 3.0, estado: 'listo' },
  ], 5)
  await $.agent.spawn(arranque('constructor'))
  expect(vistos).toEqual([{ tipo: 'freebuff', model: 'libre/rapido', prompt: 'Modelo: GLM 5.3 Flash\n\nHaz esto entero, con test primero.' }])
})

test('auto: con 3 h no cabe GLM 5.3 Flash (4x) y va el mejor que cabe, DeepSeek V4.1 Flash', async ($, on) => {
  const { vistos } = montarAuto(on, [{ id: 'beam-ollama', nota: 3.0, estado: 'listo' }], 3)
  await $.agent.spawn(arranque('constructor'))
  expect(vistos[0]?.tipo).toBe('freebuff')
  expect(vistos[0]?.prompt.startsWith('Modelo: DeepSeek V4.1 Flash\n\n')).toBe(true)
})

test('auto: freebuff sin horas solo tiene Nemotron (0,5) y Glyph (sin nota): pierde contra 3,0 del router', async ($, on) => {
  const { vistos } = montarAuto(on, [{ id: 'beam-ollama', nota: 3.0, estado: 'listo' }], 0)
  await $.agent.spawn(arranque('constructor'))
  expect(vistos[0]?.tipo).toBe('constructor')
})

test('auto: fb.py estado que no contesta cuenta como 0 horas y las horas se leen una vez cada 10 min', async ($, on) => {
  const { vistos, llamadasFb } = montarAuto(on, [{ id: 'nemotron-ultra-nvidia', nota: null, estado: 'listo' }], null)
  await $.agent.spawn(arranque('constructor'))
  await $.agent.spawn(arranque('constructor', undefined, 'Otro arreglo'))
  // el router no tiene nota (-1): Nemotron 3.5 Lightning (0,5, gratis en horas) gana
  expect(vistos.map(v => v.tipo)).toEqual(['freebuff', 'freebuff'])
  expect(vistos[0]?.prompt.startsWith('Modelo: Nemotron 3.5 Lightning')).toBe(true)
  expect(llamadasFb.length).toBe(1)
})

test('auto: el modo se guarda y no pinta ninguna línea; on la pinta y off la quita', async ($, on) => {
  const estado: { linea: string | undefined } = { linea: undefined }
  mock.store(on, {})
  on('ui.status', (_$, e) => {
    estado.linea = e.text

    return { value: undefined }
  })
  on('fs.exists', () => ({ value: false }))
  expect(texto(await $.command.run({ command: 'freebuff', args: 'auto' } as never))).toContain('automático')
  expect(estado.linea).toBeUndefined()
  await $.command.run({ command: 'freebuff', args: 'on' } as never)
  expect(estado.linea).toBe(LINEA_ON)
  await $.command.run({ command: 'freebuff', args: 'auto' } as never)
  expect(estado.linea).toBeUndefined()
  const est = texto(await $.command.run({ command: 'freebuff', args: 'estado' } as never))
  expect(est).toContain('en automático')
  expect(est).toContain('aún no ha decidido')
  await $.command.run({ command: 'freebuff', args: 'off' } as never)
  expect(estado.linea).toBeUndefined()
  expect(texto(await $.command.run({ command: 'freebuff', args: 'estado' } as never))).toContain('apagado')
})

test('on sigue mandando todo constructor a freebuff sin mirar notas ni horas', async ($, on) => {
  const { vistos, llamadasFb } = montarAuto(on, [{ id: 'glm53-nvidia', nota: 41.9, estado: 'listo' }], 5, 'on')
  await $.agent.spawn(arranque('constructor'))
  expect(vistos[0]).toEqual({ tipo: 'freebuff', model: 'libre/rapido', prompt: 'Haz esto entero, con test primero.' })
  expect(llamadasFb.length).toBe(0)
})

// ---------------------------------------------------------------------------- ajustes compartidos con el panel de /modelos

const mismaRuta = (a: string, b: string): boolean => a.replaceAll('\\', '/').toLowerCase() === b.toLowerCase()

/** El archivo de ajustes que también escribe el panel de /modelos; las escrituras quedan apuntadas. */
const montarAjustes = (on: Parameters<typeof mock.env>[0], ajustes: unknown, guardado: Record<string, unknown> = {}) => {
  const r = montar(on, { guardado })
  const escritos: { ruta: string; texto: string }[] = []
  on('fs.read', (_$, e) => {
    if (ajustes !== undefined && mismaRuta(e.path, AJUSTES_JSON)) return { value: JSON.stringify(ajustes) } as never
    throw new Error('no existe')
  })
  on('fs.write', (_$, e) => {
    escritos.push({ ruta: e.path, texto: e.text })

    return { value: undefined } as never
  })
  on('fs.exists', () => ({ value: false }))

  return { ...r, escritos }
}

test('el modo del archivo compartido manda sobre el almacén: on con modelo fijado pasa «Modelo:» a freebuff', async ($, on) => {
  const { vistos } = montarAjustes(on, { modo: 'on', modelo: 'DeepSeek V4.1 Flash' }, { modo: 'off' })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos[0]).toEqual({ tipo: 'freebuff', model: 'libre/rapido', prompt: 'Modelo: DeepSeek V4.1 Flash\n\nHaz esto entero, con test primero.' })
})

test('archivo compartido en off: el constructor sigue como venía aunque el almacén diga on', async ($, on) => {
  const { vistos } = montarAjustes(on, { modo: 'off', modelo: null }, { modo: 'on' })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos[0]?.tipo).toBe('constructor')
})

test('/freebuff on|auto|off escriben el archivo compartido sin modelo fijado, para que el panel lo vea', async ($, on) => {
  const { escritos } = montarAjustes(on, undefined)
  await $.command.run({ command: 'freebuff', args: 'auto' } as never)
  await $.command.run({ command: 'freebuff', args: 'on' } as never)
  const ultimo = escritos.at(-1)
  expect(mismaRuta(ultimo?.ruta ?? '', AJUSTES_JSON)).toBe(true)
  expect(JSON.parse(ultimo?.texto ?? '{}')).toEqual({ modo: 'on', modelo: null })
  expect(escritos.length).toBe(2)
})

test('/freebuff estado dice el modelo fijado desde el panel', async ($, on) => {
  montarAjustes(on, { modo: 'on', modelo: 'GLM 5.3 Flash' })
  expect(texto(await $.command.run({ command: 'freebuff', args: 'estado' } as never))).toContain('fijado: GLM 5.3 Flash')
})

test('si el panel cambió el modo, el siguiente agente pone la línea al día', async ($, on) => {
  const { estado } = montarAjustes(on, { modo: 'on', modelo: null })
  await $.agent.spawn(arranque('Explore'))
  expect(estado.linea).toBe(LINEA_ON)
})

test('al empezar sin archivo compartido, lo crea con el modo que había en el almacén (para que el panel lo vea)', async ($, on) => {
  const { escritos } = montarAjustes(on, undefined, { modo: 'auto' })
  on('command.register', () => ({ value: { command: 'freebuff' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: 'C:/x' } as never)
  expect(escritos.length).toBe(1)
  expect(JSON.parse(escritos[0]?.texto ?? '{}')).toEqual({ modo: 'auto', modelo: null })
})

test('al empezar con archivo compartido, no lo pisa', async ($, on) => {
  const { escritos, estado } = montarAjustes(on, { modo: 'on', modelo: 'GLM 5.3 Flash' }, { modo: 'off' })
  on('command.register', () => ({ value: { command: 'freebuff' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: 'C:/x' } as never)
  expect(escritos.length).toBe(0)
  expect(estado.linea).toBe(LINEA_ON)
})

// ---------------------------------------------------------------------------- ceder ante opencode

/** Los dos archivos de modo: el de freebuff (AJUSTES_JSON) y el de opencode (OPENCODE_JSON). */
const montarCesion = (on: Parameters<typeof mock.env>[0], freebuff: unknown, opencode: unknown) => {
  const r = montar(on)
  on('fs.read', (_$, e) => {
    if (mismaRuta(e.path, AJUSTES_JSON)) return { value: JSON.stringify(freebuff) } as never
    if (opencode !== undefined && mismaRuta(e.path, OPENCODE_JSON)) return { value: JSON.stringify(opencode) } as never
    throw new Error('no existe')
  })
  on('fs.exists', () => ({ value: false }))

  return r
}

test('opencode on y freebuff auto: freebuff cede y el constructor sigue como venía', async ($, on) => {
  const { vistos } = montarCesion(on, { modo: 'auto', modelo: null }, { modo: 'on', modelo: null })
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos.map(v => v.tipo)).toEqual(['constructor'])
})

test('opencode on y freebuff on: freebuff no cede', async ($, on) => {
  const { vistos } = montarCesion(on, { modo: 'on', modelo: null }, { modo: 'on', modelo: null })
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos.map(v => v.tipo)).toEqual(['freebuff'])
})

test('opencode off, en auto o sin archivo: freebuff on sigue igual', async ($, on) => {
  const { vistos } = montarCesion(on, { modo: 'on', modelo: null }, undefined)
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos.map(v => v.tipo)).toEqual(['freebuff'])
})
