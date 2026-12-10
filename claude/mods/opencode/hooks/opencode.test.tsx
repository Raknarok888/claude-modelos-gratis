import type { AgentSpawnInput, Register } from 'claude-code'
import { expect, mock, test } from 'claude-code/testing'

import { AJUSTES_JSON, AVISO_SIN_ROUTER, DISPONIBLES_JSON, ENFRIAR_MS, FREEBUFF_JSON, LINEA_ON, OC_PY, POTENCIA_JSON, URL_ROUTER } from './register'

// Las operaciones del motor (http.fetch, process.run, fs.*) se responden con { value }.
const ok = (texto: string) => ({ value: { status: 200, ok: true, headers: {}, text: texto } })
const salida = (stdout: string, exitCode = 0) => ({ value: { exitCode, stdout, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } })
const SALUD = JSON.stringify({ ok: true, app: 'modelos-libres', modo: 'libre', version: '0.2.0' })

const texto = (r: unknown): string => String((r as { text?: string }).text)
const norm = (p: string): string => p.replaceAll('\\', '/').toLowerCase()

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
type Fila = { id: string; nota: number | null; estado: string }

/** La tabla de potencia real reducida: tres modelos de opencode con sus notas de código. */
const POTENCIA = JSON.stringify({
  modelos: {
    'glm53-nvidia': { notas: { 'codigo-agentes': 41.9 } },
    'oc:glm-5.3-flash-free': { notas: { 'codigo-agentes': 32.8 }, nombre_opencode: 'opencode/glm-5.3-flash-free' },
    'oc:deepseek-v4.1-flash-free': { notas: { 'codigo-agentes': 26.8 }, nombre_opencode: 'opencode/deepseek-v4.1-flash-free' },
    'oc:nemotron-or': { notas: { 'codigo-agentes': 0.5 }, nombre_opencode: 'openrouter/nvidia/nemotron-3-ultra-550b-a55b:free' },
    'oc:big-pickle': { notas: { 'codigo-agentes': null }, nombre_opencode: 'opencode/big-pickle' },
  },
})

type Opciones = {
  router?: boolean
  base?: string | null
  /** contenido de ~/.opencode-mod/modo.json (undefined = no existe) */
  ajustes?: unknown
  /** contenido de ~/.freebuff/modo.json */
  freebuff?: unknown
  disponibles?: unknown
  potencia?: string | null
  cadena?: Fila[]
  /** fallos del mundo de debajo */
  falla?: { escritura?: boolean; entorno?: boolean; proceso?: 'codigo' | 'excepcion' }
}

/** El reloj de las pruebas arranca a las 10 h para que «hace 1 s» no sea negativo. */
const AHORA = 10 * 3_600_000

/**
 * El mundo de debajo: archivos en memoria (modo de opencode y de freebuff, disponibles, potencia), entorno, reloj, el router
 * (vivo o no, con su cadena de código) y lo que llega al motor: cada agente lanzado, cada aviso y la línea de estado.
 */
const montar = (on: Parameters<typeof mock.env>[0], o: Opciones = {}) => {
  const { router = true, base = URL_ROUTER, cadena = [{ id: 'beam-ollama', nota: 3.0, estado: 'listo' }] } = o
  const vistos: Visto[] = []
  const avisos: { id: string; text: string | undefined }[] = []
  const estado: { linea: string | undefined } = { linea: undefined }
  const escritos: { ruta: string; texto: string }[] = []
  const lanzadas: (readonly string[])[] = []
  const archivos = new Map<string, string>()
  if (o.ajustes !== undefined) archivos.set(norm(AJUSTES_JSON), JSON.stringify(o.ajustes))
  if (o.freebuff !== undefined) archivos.set(norm(FREEBUFF_JSON), JSON.stringify(o.freebuff))
  if (o.disponibles !== undefined) archivos.set(norm(DISPONIBLES_JSON), JSON.stringify(o.disponibles))
  if (o.potencia !== null) archivos.set(norm(POTENCIA_JSON), o.potencia ?? POTENCIA)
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
  mock.store(on, {})
  if (o.falla?.entorno === true) {
    on('env.get', () => {
      throw new Error('sin entorno')
    })
  } else {
    mock.env(on, base === null ? {} : { ANTHROPIC_BASE_URL: base })
  }
  mock.clock(on, { now: AHORA })
  on('http.fetch', (_$, e) => {
    if (!router) throw new Error('conexión rechazada')

    return (e.url.endsWith('/_libre/estado') ? ok(JSON.stringify({ orden: 'potencia', cadena: { codigo: cadena } })) : ok(SALUD)) as never
  })
  on('fs.read', (_$, e) => {
    const t = archivos.get(norm(e.path))
    if (t === undefined) throw new Error('no existe')

    return { value: t } as never
  })
  on('fs.write', (_$, e) => {
    if (o.falla?.escritura === true) throw new Error('disco lleno')
    escritos.push({ ruta: e.path, texto: e.text })
    archivos.set(norm(e.path), e.text)

    return { value: undefined } as never
  })
  on('fs.exists', () => ({ value: false }))
  on('process.run', (_$, e) => {
    lanzadas.push(e.argv)
    if (o.falla?.proceso === 'excepcion') throw new Error('sin python')

    return salida('', o.falla?.proceso === 'codigo' ? 1 : 0) as never
  })

  return { vistos, avisos, estado, escritos, lanzadas }
}

const cmd = async ($: { command: { run: (x: never) => Promise<unknown> } }, args: string): Promise<string> =>
  texto(await $.command.run({ command: 'opencode', args } as never))

// ---------------------------------------------------------------------------- /opencode on|off|estado

test('/opencode on enciende, lo guarda en el archivo compartido y pone la línea discreta; off la quita', async ($, on) => {
  const { estado, escritos } = montar(on)
  expect(await cmd($ as never, 'on')).toContain('encendido')
  expect(estado.linea).toBe(LINEA_ON)
  expect(JSON.parse(escritos.at(-1)?.texto ?? '{}')).toEqual({ modo: 'on', modelo: null })
  expect(norm(escritos.at(-1)?.ruta ?? '')).toBe(norm(AJUSTES_JSON))
  expect(await cmd($ as never, 'estado')).toContain('encendido')
  expect(await cmd($ as never, 'off')).toContain('apagado')
  expect(estado.linea).toBeUndefined()
  expect(await cmd($ as never, 'estado')).toContain('apagado')
})

test('/opencode on <modelo> fija el modelo y estado lo dice', async ($, on) => {
  const { escritos } = montar(on)
  await cmd($ as never, 'on opencode/glm-5.3-flash-free')
  expect(JSON.parse(escritos.at(-1)?.texto ?? '{}')).toEqual({ modo: 'on', modelo: 'opencode/glm-5.3-flash-free' })
  expect(await cmd($ as never, 'estado')).toContain('fijado: opencode/glm-5.3-flash-free')
})

test('al empezar la sesión, si quedó encendido, vuelve la línea «opencode on»; apagado o sin archivo, ninguna', async ($, on) => {
  const { estado } = montar(on, { ajustes: { modo: 'on', modelo: null } })
  on('command.register', () => ({ value: { command: 'opencode' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  expect(estado.linea).toBe(LINEA_ON)
})

test('apagado por defecto (sin archivo): sesión nueva sin línea de estado', async ($, on) => {
  const { estado } = montar(on)
  on('command.register', () => ({ value: { command: 'opencode' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  expect(estado.linea).toBeUndefined()
})

test('/opencode estado: mejor modelo disponible y agentes mandados', async ($, on) => {
  montar(on)
  const r = await cmd($ as never, 'estado')
  expect(r).toContain('apagado')
  expect(r).toContain('opencode/glm-5.3-flash-free (nota 32.8)')
  expect(r).toContain('0 agentes')
})

test('/opencode estado: un modelo enfriado (falló hace menos de 3 h) no es el mejor; pasado el plazo vuelve', async ($, on) => {
  const ahora = AHORA
  montar(on, { disponibles: { 'opencode/glm-5.3-flash-free': { ok: false, motivo: 'cuota', ts: ahora - 1000 } } })
  expect(await cmd($ as never, 'estado')).toContain('opencode/deepseek-v4.1-flash-free (nota 26.8)')
})

test('/opencode estado: fallo viejo (más de 3 h) ya no enfría', async ($, on) => {
  const ahora = AHORA
  montar(on, { disponibles: { 'opencode/glm-5.3-flash-free': { ok: false, motivo: 'cuota', ts: ahora - ENFRIAR_MS - 1000 } } })
  expect(await cmd($ as never, 'estado')).toContain('opencode/glm-5.3-flash-free (nota 32.8)')
})

test('/opencode estado sin potencia.json dice «ninguno» y no se rompe', async ($, on) => {
  montar(on, { potencia: null })
  expect(await cmd($ as never, 'estado')).toContain('Mejor modelo disponible: ninguno')
})

test('/opencode estado sin entradas oc:* dice «ninguno»', async ($, on) => {
  montar(on, { potencia: JSON.stringify({ modelos: { 'glm53-nvidia': { notas: { 'codigo-agentes': 41.9 } } } }) })
  expect(await cmd($ as never, 'estado')).toContain('Mejor modelo disponible: ninguno')
})

test('/opencode probar lanza «oc.py probar --fondo» y vuelve', async ($, on) => {
  const { lanzadas } = montar(on)
  expect(await cmd($ as never, 'probar')).toContain('segundo plano')
  expect(lanzadas).toEqual([['python', OC_PY, 'probar', '--fondo']])
})

test('/opencode probar con oc.py que falla lo dice sin romperse', async ($, on) => {
  montar(on, { falla: { proceso: 'codigo' } })
  expect(await cmd($ as never, 'probar')).toContain('no arrancó')
})

test('/opencode probar con el proceso que revienta lo dice sin romperse', async ($, on) => {
  montar(on, { falla: { proceso: 'excepcion' } })
  expect(await cmd($ as never, 'probar')).toContain('no arrancó')
})

// Desde la consola lateral (T5) un texto que no es orden ya no explica el uso: es un mensaje para opencode (ver consola.test.tsx).
test('/opencode con un texto que no es orden lo manda como mensaje a consola.py, no explica el uso', async ($, on) => {
  montar(on)
  expect(await cmd($ as never, 'tal')).not.toContain('/opencode on [modelo]|off|auto|estado|probar')
})

test('si el archivo no se puede escribir, /opencode on lo dice y no enciende', async ($, on) => {
  const { estado } = montar(on, { falla: { escritura: true } })
  expect(await cmd($ as never, 'on')).toContain('el modo no cambió')
  expect(estado.linea).toBeUndefined()
})

// ---------------------------------------------------------------------------- reparto de agentes (agent.spawn)

const ENCENDIDO = { modo: 'on', modelo: null }

test('encendido y con router: constructor pasa a opencode en libre/rapido con «Modelo: auto», y estado lo cuenta', async ($, on) => {
  const { vistos, avisos } = montar(on, { ajustes: ENCENDIDO })
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  await $.agent.spawn(arranque('constructor'))
  const esperado = { tipo: 'opencode', model: 'libre/rapido', prompt: 'Modelo: auto\n\nHaz esto entero, con test primero.' }
  expect(vistos).toEqual([esperado, esperado])
  expect(avisos).toEqual([])
  expect(await cmd($ as never, 'estado')).toContain('2 agentes')
})

test('encendido con modelo fijado: el prompt lleva ese modelo', async ($, on) => {
  const { vistos } = montar(on, { ajustes: { modo: 'on', modelo: 'opencode/beam-free' } })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos[0]).toEqual({ tipo: 'opencode', model: 'libre/rapido', prompt: 'Modelo: opencode/beam-free\n\nHaz esto entero, con test primero.' })
})

test('encendido sin router: el agente sigue como venía y se avisa una sola vez', async ($, on) => {
  const { vistos, avisos } = montar(on, { router: false, ajustes: ENCENDIDO })
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  await $.agent.spawn(arranque('constructor', 'claude-opus-5-5'))
  expect(vistos.map(v => [v.tipo, v.model])).toEqual([
    ['constructor', 'claude-sonnet-5-5'],
    ['constructor', 'claude-opus-5-5'],
  ])
  expect(avisos.filter(a => a.text !== undefined)).toEqual([{ id: 'tu-constructor-Arreglar el bug-claude-sonnet-5-5', text: AVISO_SIN_ROUTER }])
})

test('encendido con la sesión directa a Anthropic o por otra URL: sin cambio y aviso', async ($, on) => {
  const { vistos, avisos } = montar(on, { base: null, ajustes: ENCENDIDO })
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos.map(v => v.tipo)).toEqual(['constructor'])
  expect(avisos.length).toBe(1)
})

test('encendido con ANTHROPIC_BASE_URL ajena (no el router local): sin cambio', async ($, on) => {
  const { vistos } = montar(on, { base: 'https://api.anthropic.com', ajustes: ENCENDIDO })
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos.map(v => v.tipo)).toEqual(['constructor'])
})

test('localhost y barra final cuentan como el mismo router', async ($, on) => {
  const { vistos } = montar(on, { base: 'http://localhost:8795/', ajustes: ENCENDIDO })
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos.map(v => v.tipo)).toEqual(['opencode'])
})

test('apagado (sin archivo): nada cambia y no se avisa', async ($, on) => {
  const { vistos, avisos } = montar(on)
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos).toEqual([{ tipo: 'constructor', model: 'claude-sonnet-5-5', prompt: 'Haz esto entero, con test primero.' }])
  expect(avisos).toEqual([])
})

test('apagado explícito en el archivo: tampoco toca nada', async ($, on) => {
  const { vistos } = montar(on, { ajustes: { modo: 'off', modelo: null } })
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos.map(v => v.tipo)).toEqual(['constructor'])
})

test('archivo con basura: cuenta como apagado', async ($, on) => {
  const { vistos } = montar(on, { ajustes: { modo: 'quizas' } })
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos.map(v => v.tipo)).toEqual(['constructor'])
})

test('encendido: no toca Explore/Plan/fork/fable/opencode/freebuff ni los demás tipos', async ($, on) => {
  const { vistos, avisos } = montar(on, { ajustes: ENCENDIDO })
  const casos: [string, string | undefined, Partial<AgentSpawnInput>?][] = [
    ['constructor', 'claude-sonnet-5-5', { fork: true }],
    ['fork', undefined, { fork: true }],
    ['Plan', 'claude-opus-5-5'],
    ['constructor', 'fable'],
    ['constructor', 'claude-fable-5'],
    ['opencode', 'libre/rapido'],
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

test('encendido: general-purpose de código (según cerebro) pasa a opencode; el que no es de código, no', { plugins: [cerebroFalso] }, async ($, on) => {
  const { vistos } = montar(on, { ajustes: ENCENDIDO })
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', 'Arreglar el bug'))
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', 'Escribir el módulo entero'))
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', 'Buscar fuentes web'))
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', 'Algo sin categoría'))
  expect(vistos.map(v => v.tipo)).toEqual(['opencode', 'opencode', 'general-purpose', 'general-purpose'])
})

test('encendido sin cerebro: general-purpose no se toca', async ($, on) => {
  const { vistos } = montar(on, { ajustes: ENCENDIDO })
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', 'Arreglar el bug'))
  expect(vistos.map(v => v.tipo)).toEqual(['general-purpose'])
})

/** Otro mod (el modelos, por ejemplo) que corre antes y ya reescribió el agente a opencode con su propio modelo. */
const reescritorPrevio = {
  name: 'otro',
  tier: 'prepend' as const,
  register: (on: Parameters<Register>[0]) => {
    on('agent.spawn', ($, e, next) => next({ ...e, subagentType: 'opencode', model: 'libre/otro', prompt: `${e.prompt} [otro]` }))
  },
}

test('orden contrario: si otro mod ya lo mandó a opencode, este hook no lo toca ni lo cuenta', { plugins: [reescritorPrevio] }, async ($, on) => {
  const { vistos, avisos } = montar(on, { ajustes: ENCENDIDO })
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos).toEqual([{ tipo: 'opencode', model: 'libre/otro', prompt: 'Haz esto entero, con test primero. [otro]' }])
  expect(avisos).toEqual([])
  expect(await cmd($ as never, 'estado')).toContain('0 agentes')
})

test('si leer el entorno falla, el agente sigue como venía', async ($, on) => {
  const { vistos } = montar(on, { ajustes: ENCENDIDO, falla: { entorno: true } })
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5'))
  expect(vistos.map(v => v.tipo)).toEqual(['constructor'])
})

// ---------------------------------------------------------------------------- ceder ante freebuff

test('freebuff on y opencode auto: opencode cede', async ($, on) => {
  const { vistos } = montar(on, { ajustes: { modo: 'auto', modelo: null }, freebuff: { modo: 'on', modelo: null }, cadena: [{ id: 'x', nota: 1, estado: 'listo' }] })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos.map(v => v.tipo)).toEqual(['constructor'])
})

test('freebuff on y opencode on: gana opencode', async ($, on) => {
  const { vistos } = montar(on, { ajustes: ENCENDIDO, freebuff: { modo: 'on', modelo: null } })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos.map(v => v.tipo)).toEqual(['opencode'])
})

test('freebuff off o en auto no impide a opencode on', async ($, on) => {
  const { vistos } = montar(on, { ajustes: ENCENDIDO, freebuff: { modo: 'auto', modelo: null } })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos.map(v => v.tipo)).toEqual(['opencode'])
})

// ---------------------------------------------------------------------------- modo auto: el más potente gana

const AUTO = { modo: 'auto', modelo: null }

test('auto: GLM-5.3 del router libre (41,9) gana a todo opencode y el constructor sigue por el router', async ($, on) => {
  const { vistos } = montar(on, { ajustes: AUTO, cadena: [{ id: 'glm53-nvidia', nota: 41.9, estado: 'listo' }] })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos).toEqual([{ tipo: 'constructor', model: undefined, prompt: 'Haz esto entero, con test primero.' }])
  expect(await cmd($ as never, 'estado')).toContain('Último en auto: router')
})

test('auto: GLM-5.3 en cuarentena y el primer libre con 3,0 → opencode con GLM-5.3-Flash (32,8)', async ($, on) => {
  const { vistos } = montar(on, {
    ajustes: AUTO,
    cadena: [
      { id: 'glm53-nvidia', nota: 41.9, estado: 'cuarentena' },
      { id: 'beam-ollama', nota: 3.0, estado: 'listo' },
    ],
  })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos).toEqual([{ tipo: 'opencode', model: 'libre/rapido', prompt: 'Modelo: auto\n\nHaz esto entero, con test primero.' }])
})

test('auto: con el mejor enfriado va el siguiente, DeepSeek V4.1 Flash (26,8)', async ($, on) => {
  const ahora = AHORA
  const { vistos } = montar(on, {
    ajustes: AUTO,
    disponibles: { 'opencode/glm-5.3-flash-free': { ok: false, motivo: 'cuota', ts: ahora } },
    cadena: [{ id: 'beam-ollama', nota: 3.0, estado: 'listo' }],
  })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos[0]?.tipo).toBe('opencode')
  expect(vistos[0]?.prompt.startsWith('Modelo: auto\n\n')).toBe(true)
})

test('auto: con todos los de nota enfriados solo queda Nemotron (0,5) y pierde contra 3,0 del router', async ($, on) => {
  const ahora = AHORA
  const { vistos } = montar(on, {
    ajustes: AUTO,
    disponibles: {
      'opencode/glm-5.3-flash-free': { ok: false, motivo: 'cuota', ts: ahora },
      'opencode/deepseek-v4.1-flash-free': { ok: false, motivo: 'colgado', ts: ahora },
    },
    cadena: [{ id: 'beam-ollama', nota: 3.0, estado: 'listo' }],
  })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos[0]?.tipo).toBe('constructor')
})

test('auto: empate de nota no cambia de manos (hace falta MÁS nota)', async ($, on) => {
  const { vistos } = montar(on, { ajustes: AUTO, cadena: [{ id: 'igual', nota: 32.8, estado: 'listo' }] })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos[0]?.tipo).toBe('constructor')
})

test('auto: router sin nota (-1) pierde contra cualquier nota de opencode', async ($, on) => {
  const { vistos } = montar(on, { ajustes: AUTO, cadena: [{ id: 'nemotron-ultra-nvidia', nota: null, estado: 'listo' }] })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos[0]?.tipo).toBe('opencode')
})

test('auto sin entradas oc:* en potencia: el constructor sigue en Claude', async ($, on) => {
  const { vistos } = montar(on, { ajustes: AUTO, potencia: JSON.stringify({ modelos: {} }) })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos[0]?.tipo).toBe('constructor')
})

test('auto sin router: sigue en Claude y se avisa una vez', async ($, on) => {
  const { vistos, avisos } = montar(on, { router: false, ajustes: AUTO })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos[0]?.tipo).toBe('constructor')
  expect(avisos.filter(a => a.text === AVISO_SIN_ROUTER).length).toBe(1)
})

test('auto: el modo se guarda y no pinta línea; on la pinta y off la quita', async ($, on) => {
  const { estado } = montar(on)
  expect(await cmd($ as never, 'auto')).toContain('automático')
  expect(estado.linea).toBeUndefined()
  await cmd($ as never, 'on')
  expect(estado.linea).toBe(LINEA_ON)
  await cmd($ as never, 'auto')
  expect(estado.linea).toBeUndefined()
  const est = await cmd($ as never, 'estado')
  expect(est).toContain('en automático')
  expect(est).toContain('aún no ha decidido')
  await cmd($ as never, 'off')
  expect(estado.linea).toBeUndefined()
  expect(await cmd($ as never, 'estado')).toContain('apagado')
})

test('on sigue mandando todo constructor a opencode sin mirar notas', async ($, on) => {
  const { vistos } = montar(on, { ajustes: ENCENDIDO, cadena: [{ id: 'glm53-nvidia', nota: 41.9, estado: 'listo' }] })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos[0]).toEqual({ tipo: 'opencode', model: 'libre/rapido', prompt: 'Modelo: auto\n\nHaz esto entero, con test primero.' })
})

test('si el panel cambió el modo, el siguiente agente pone la línea al día', async ($, on) => {
  const { estado } = montar(on, { ajustes: ENCENDIDO })
  await $.agent.spawn(arranque('Explore'))
  expect(estado.linea).toBe(LINEA_ON)
})

// ---------------------------------------------------------------------------- hallazgos de la revisión (25-10)

test('agente «opencode» lanzado directo con model haiku: sale por libre/rapido aunque opencode esté apagado', async ($, on) => {
  const { vistos } = montar(on)
  await $.agent.spawn(arranque('opencode', 'haiku'))
  await $.agent.spawn(arranque('opencode'))
  expect(vistos.map(v => [v.tipo, v.model])).toEqual([['opencode', 'libre/rapido'], ['opencode', 'libre/rapido']])
})

test('agente «opencode» lanzado directo sin router: se rechaza, nunca sale por Claude', async ($, on) => {
  const { vistos } = montar(on, { router: false })
  const r = await $.agent.spawn(arranque('opencode', 'haiku')).catch((err: unknown) => ({ deny: String(err) }))
  expect(String((r as { deny?: string }).deny)).toContain('router')
  expect(vistos).toEqual([])
})

test('auto: el prompt lleva «Modelo: auto» (oc.py elige y conserva el respaldo), no el id ganador', async ($, on) => {
  const { vistos } = montar(on, {
    ajustes: AUTO,
    cadena: [
      { id: 'glm53-nvidia', nota: 41.9, estado: 'cuarentena' },
      { id: 'beam-ollama', nota: 3.0, estado: 'listo' },
    ],
  })
  await $.agent.spawn(arranque('constructor'))
  expect(vistos).toEqual([{ tipo: 'opencode', model: 'libre/rapido', prompt: 'Modelo: auto\n\nHaz esto entero, con test primero.' }])
})

test('/opencode on con un modelo de pago, mal escrito o con basura: no es la orden (va al motor como mensaje) y no escribe modo.json', async ($, on) => {
  const { escritos, estado } = montar(on)
  for (const m of ['opencode/claude-sonnet-4', 'gpt-5', 'opencode/x-free; rm -rf', 'openrouter/foo:free:paid', 'nvidia/z-ai/glm-5.3-pro', 'google/gemini-3.5-pro']) {
    expect(await cmd($ as never, `on ${m}`)).not.toContain('encendido')
  }
  expect(escritos).toEqual([])
  expect(estado.linea).toBeUndefined()
})

test('/opencode on con modelos gratis válidos (-free, :free, big-pickle, ollama de la lista) sí se guarda', async ($, on) => {
  const { escritos } = montar(on)
  for (const m of ['opencode/beam-free', 'openrouter/nvidia/nemotron-3-ultra-550b-a55b:free', 'opencode/big-pickle', 'ollama-cloud/gpt-oss:20b', 'nvidia/z-ai/glm-5.3', 'google/gemini-3.5-flash-lite']) {
    expect(await cmd($ as never, `on ${m}`)).toContain('encendido')
  }
  expect(escritos.length).toBe(6)
})

test('auto: un modelo que cobró (motivo «cobra») no vuelve a ser candidato pasadas las 3 h', async ($, on) => {
  montar(on, { disponibles: { 'opencode/glm-5.3-flash-free': { ok: false, motivo: 'cobra', ts: AHORA - ENFRIAR_MS - 1000 } } })
  expect(await cmd($ as never, 'estado')).toContain('opencode/deepseek-v4.1-flash-free (nota 26.8)')
})

test('un fallo no «cobra» pasadas las 3 h sí vuelve (cuota)', async ($, on) => {
  montar(on, { disponibles: { 'opencode/glm-5.3-flash-free': { ok: false, motivo: 'cuota', ts: AHORA - ENFRIAR_MS - 1000 } } })
  expect(await cmd($ as never, 'estado')).toContain('opencode/glm-5.3-flash-free (nota 32.8)')
})
