import type { AgentSpawnInput, Register } from 'claude-code'
import { expect, mock, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'

import {
  ajustar,
  columnasFicha,
  corto,
  detectarSesion,
  estadoOpencode,
  etiquetaCtx,
  filasCodigo,
  freeEnUso,
  lineaEstado,
  nombreCorto,
  VENTANA_EN_USO_MS,
  lineaMedida,
  motivoLlano,
  nivelLibreDe,
  nivelDe,
  NIVELES,
  primeroListo,
  quienVa,
  RECORDATORIO_LIBRE,
  SIN_ROUTER_OPENCODE,
  usoFijar,
  resumenLinea,
  textoDeMensaje,
  textoEstado,
  textoGratis,
  tiempo,
  URL_ROUTER,
} from './register'
import type { EstadoRouter, Fila, FilaCadena, PanelFreebuff, PanelOpencode } from '../types'

const PANE = {
  plugin: 'modelos',
  surface: 'terminal',
  component: 'Pane',
  requestId: 'modelos',
  props: { title: 'Modelos', isFocused: true, bodyColumns: 110, placement: 'dock' } as never,
} as const

/** Un nodo del árbol que dibujó el panel (ui.drawn()). */
type Nodo = { type?: string; props?: Record<string, unknown>; children?: (Nodo | string)[] }
/** Todo el texto de un árbol, sin separadores: lo que se ve, de izquierda a derecha y de arriba abajo. */
const textoDe = (n: Nodo | string | undefined | unknown): string =>
  typeof n === 'string' ? n : ((n as Nodo | undefined)?.children ?? []).map(textoDe).join('')
/** Todos los nodos de un árbol, en orden de dibujo. */
const nodosDe = (n: unknown, acc: Nodo[] = []): Nodo[] => {
  if (typeof n === 'object' && n !== null) {
    acc.push(n as Nodo)
    for (const h of (n as Nodo).children ?? []) nodosDe(h, acc)
  }

  return acc
}
const textosDe = (arbol: unknown): Nodo[] => nodosDe(arbol).filter(x => x.type === 'Text')

const fila = (alias: string, extra: Partial<Fila> = {}): Fila => ({
  alias,
  id: alias,
  proveedor: 'ollama',
  ctx: 131072,
  fijado: false,
  clave: true,
  enfriado: false,
  motivo: null,
  reintento_en: 0,
  ok: 0,
  err: 0,
  tokens_in: 0,
  tokens_out: 0,
  ultimo_ok: null,
  ultimo_error: null,
  ...extra,
})

const MUESTRA: EstadoRouter = {
  modo: 'libre',
  auto_libre: false,
  fijados: {},
  nota: '',
  pid: 1,
  alias_claude: { opus: 'dificil', fable: 'dificil', sonnet: 'medio', haiku: 'rapido' },
  niveles: {
    dificil: [
      fila('nemotron-ultra', { proveedor: 'openrouter', enfriado: true, motivo: '429 límite diario', reintento_en: 7200 }),
      fila('gpt-oss-120b-ollama', { ok: 3 }),
    ],
    medio: [fila('gpt-oss-120b-ollama'), fila('nemotron-super-ollama', { ctx: 262144 })],
    rapido: [fila('gpt-oss-20b-ollama')],
  },
  cuotas: { openrouter: { gratis_dia: { used: 2, limit: 50, remaining: 48 }, es_gratuita: true } },
  version: '0.2.0',
}
const MUESTRA_JSON = JSON.stringify(MUESTRA)

// Las operaciones del motor (http.fetch, process.run) se responden con { value }.
const ok = (texto: string, cab: Record<string, string> = {}) => ({ value: { status: 200, ok: true, headers: cab, text: texto } })
const salida = (stdout: string) => ({ value: { exitCode: 0, stdout, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } })

test('formatos: contexto, tiempo y estado de cada modelo', () => {
  expect(etiquetaCtx(1048576)).toBe('1M')
  expect(etiquetaCtx(262144)).toBe('262k')
  expect(etiquetaCtx(0)).toBe('?')
  expect(tiempo(45)).toBe('45 s')
  expect(tiempo(600)).toBe('10 min')
  expect(tiempo(7200)).toBe('2 h')
  expect(corto('una   frase  larga', 8)).toBe('una fra…')
  expect(ajustar('ab', 4)).toBe('ab  ')
  expect(textoEstado(fila('a'))).toBe('listo')
  expect(textoEstado(fila('a', { clave: false }))).toBe('sin clave')
  expect(textoEstado(fila('a', { enfriado: true, motivo: '429 límite diario', reintento_en: 7200 }))).toBe(
    '2 h · tope diario alcanzado',
  )
})

test('los motivos de pausa se dicen en llano', () => {
  expect(motivoLlano('429 Rate limit exceeded: free-models-per-day')).toBe('tope diario alcanzado')
  expect(motivoLlano('429 Provider returned error')).toBe('límite de uso')
  expect(motivoLlano('402 this model is not included in your free usage')).toBe('no incluido en el plan gratis')
  expect(motivoLlano('401 invalid key')).toBe('sin acceso con esa clave')
  expect(motivoLlano('410 kimi-k2.5 was retired')).toBe('modelo retirado')
  expect(motivoLlano('400 max_tokens exceeds')).toBe('rechazó la petición')
  expect(motivoLlano('503 overloaded')).toBe('servidor caído')
  expect(motivoLlano('0 el stream se cortó a medias')).toBe('cortó la respuesta a medias')
  expect(motivoLlano('0 TimeoutError')).toBe('sin conexión')
  expect(motivoLlano(null)).toBe('sin motivo')
  expect(motivoLlano('403 thinkingmachines/inkling-small:free is only available on agentic harnesses')).toBe(
    'solo desde apps de su lista',
  )
})

test('los niveles se pueden escribir como se ven en el panel', () => {
  expect(nivelDe('Fácil')).toBe('rapido')
  expect(nivelDe('facil')).toBe('rapido')
  expect(nivelDe('Difícil')).toBe('dificil')
  expect(nivelDe('medio')).toBe('medio')
  expect(nivelDe('nada')).toBeUndefined()
  expect(usoFijar(MUESTRA)).toContain('Difícil: nemotron-ultra, gpt-oss-120b-ollama')
  expect(usoFijar(MUESTRA)).toContain('Fácil: gpt-oss-20b-ollama')
})

test('el primero listo salta los que están en pausa y el resumen lo dice en una línea', () => {
  expect(primeroListo(MUESTRA.niveles.dificil ?? [])?.alias).toBe('gpt-oss-120b-ollama')
  expect(primeroListo([fila('x', { clave: false })])).toBeUndefined()
  expect(resumenLinea(MUESTRA)).toBe('libre · difícil gpt-oss-120b-ollama · medio gpt-oss-120b-ollama · fácil gpt-oss-20b-ollama')
  expect(resumenLinea({ ...MUESTRA, modo: 'anthropic', auto_libre: true })).toBe(
    'Anthropic (tu cuenta) · pasa solo a libre si se acaban los créditos',
  )
  expect(NIVELES.map(n => n.pide)).toEqual(['opus', 'sonnet', 'haiku'])
})

test('en modo Anthropic el mod no pone línea de estado; en libre sí', () => {
  expect(lineaEstado({ ...MUESTRA, modo: 'anthropic', auto_libre: true }, 'router')).toBeUndefined()
  expect(lineaEstado(MUESTRA, 'router')).toBe(resumenLinea(MUESTRA))
  expect(lineaEstado({ ...MUESTRA, modo: 'anthropic' }, 'libre')).toContain('libre · difícil')
})

test('nombre corto de un alias del router', () => {
  expect(nombreCorto('qwen35-397b-ovh')).toBe('qwen')
  expect(nombreCorto('nemotron-ultra-nvidia')).toBe('nemotron')
  expect(nombreCorto('dots3-note')).toBe('dots')
  expect(nombreCorto('qwen7b-freeai')).toBe('qwen')
  expect(nombreCorto('gemini35-flash-lite')).toBe('gemini')
})

test('free en uso: solo los que respondieron hace poco, el más reciente primero y sin repetir nombre', () => {
  const estadoCon = (oks: Record<string, number>): EstadoRouter => ({
    ...MUESTRA,
    niveles: {
      dificil: Object.entries(oks).map(([a, ok]) => fila(a, { ok })),
      medio: [fila('qwen35-397b-ovh', { ok: oks['qwen35-397b-ovh'] ?? 0 })],
    },
  })
  const base = freeEnUso({}, estadoCon({ 'qwen35-397b-ovh': 5, 'nemotron-ultra-nvidia': 2, 'dots3-note': 0, 'qwen36-27b-ovh': 1 }), 1000)
  expect(base.nombres).toEqual([])
  const t1 = freeEnUso(base.vistos, estadoCon({ 'qwen35-397b-ovh': 6, 'nemotron-ultra-nvidia': 2, 'dots3-note': 0, 'qwen36-27b-ovh': 1 }), 2000)
  expect(t1.nombres).toEqual(['qwen'])
  const t2 = freeEnUso(t1.vistos, estadoCon({ 'qwen35-397b-ovh': 6, 'nemotron-ultra-nvidia': 3, 'dots3-note': 1, 'qwen36-27b-ovh': 2 }), 3000)
  expect(t2.nombres).toEqual(['nemotron', 'dots', 'qwen'])
  const viejo = freeEnUso(t2.vistos, estadoCon({ 'qwen35-397b-ovh': 6, 'nemotron-ultra-nvidia': 3, 'dots3-note': 1, 'qwen36-27b-ovh': 2 }), 3000 + VENTANA_EN_USO_MS + 1)
  expect(viejo.nombres).toEqual([])
})

test('el texto de una respuesta en formato Anthropic ignora el pensamiento', () => {
  const cuerpo = JSON.stringify({ content: [{ type: 'thinking', thinking: 'mmm' }, { type: 'text', text: 'Hola' }, { type: 'text', text: 'mundo' }] })
  expect(textoDeMensaje(cuerpo)).toBe('Hola\nmundo')
  expect(textoDeMensaje('no es json')).toBe('')
})

test('cómo sale la sesión se deduce del entorno: directa, por el router o fijada en libre', async () => {
  const con = (stdout: string) => ({ process: { run: async () => ({ stdout }) } }) as never
  expect(await detectarSesion(con('|\n'))).toEqual({ sesion: 'directa', url: null })
  expect(await detectarSesion(con('http://127.0.0.1:8795|\n'))).toEqual({ sesion: 'router', url: 'http://127.0.0.1:8795' })
  expect(await detectarSesion(con('http://127.0.0.1:8797|x-libre-sesion: libre\n'))).toEqual({
    sesion: 'libre',
    url: 'http://127.0.0.1:8797',
  })
  expect(await detectarSesion(con('https://api.example.com|\n'))).toEqual({ sesion: 'directa', url: null })
  const roto = { process: { run: async () => Promise.reject(new Error('sin python')) } } as never
  expect(await detectarSesion(roto)).toEqual({ sesion: 'directa', url: null })
})

test('sin router el panel explica qué hacer', async $ => {
  const ui = await $.ui.mount(PANE)
  expect(await ui.find({ type: 'Text', text: /Router parado/ })).toBeDefined()
  expect(await ui.find({ type: 'Button', key: 'arrancar' })).toBeDefined()
  await ui.unmount()
})

test('el comando /modelos estado resume modo, niveles y cuota', async ($, on) => {
  on('http.fetch', () => ok(MUESTRA_JSON))
  const r = (await $.command.run({ command: 'modelos', args: 'estado' } as never)) as { text?: string }
  expect(String(r.text)).toContain('Esta sesión va directa a tu cuenta de Claude')
  expect(String(r.text)).toContain('Modo general del router: libre')
  expect(String(r.text)).toContain('Difícil (pide opus): gpt-oss-120b-ollama')
  expect(String(r.text)).toContain('OpenRouter gratis hoy: quedan 48 de 50')
})

test('si el router rechaza una orden, el comando lo dice en vez de fingir que salió bien', async ($, on) => {
  on('http.fetch', ($2, e) =>
    e.url.endsWith('/_libre/fijar')
      ? { value: { status: 400, ok: false, headers: {}, text: JSON.stringify({ error: 'modelo desconocido' }) } }
      : ok(MUESTRA_JSON),
  )
  const r = (await $.command.run({ command: 'modelos', args: 'fijar medio inventado' } as never)) as { text?: string }
  expect(String(r.text)).toBe('No conozco «inventado» en el nivel Medio. Puedes elegir: gpt-oss-120b-ollama, nemotron-super-ollama.')
  const r2 = (await $.command.run({ command: 'modelos', args: 'fijar facil gpt-oss-20b-ollama' } as never)) as { text?: string }
  expect(String(r2.text)).toBe('No pude fijar gpt-oss-20b-ollama: modelo desconocido')
  const r3 = (await $.command.run({ command: 'modelos', args: 'fijar' } as never)) as { text?: string }
  expect(String(r3.text)).toContain('Modelos de cada nivel')
})

test('con el router el panel enseña el modo, los niveles y el orden de cada uno', async ($, on) => {
  on('http.fetch', () => ok(MUESTRA_JSON))
  await $.command.run({ command: 'modelos', args: 'estado' } as never)
  const ui = await $.ui.mount(PANE)
  // línea de arriba: la sesión (aquí directa, a tu cuenta) y a la derecha el modo del router y la cuota de OpenRouter
  expect(await ui.find({ type: 'Text', text: /● CLAUDE/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /tu cuenta/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /router libre/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /OR 48\/50/ })).toBeDefined()
  expect(textoDe(await ui.drawn())).toContain('libre ✓')
  expect(await ui.find({ type: 'Text', text: /NIVELES/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /Difícil/ })).toBeDefined()
  expect(textoDe(await ui.drawn())).toContain('▸ Difícil')
  // en el nivel difícil el primero está en pausa y se ve el motivo en llano
  expect(await ui.find({ type: 'Text', text: /◌ 2 h · tope diario alcanzado/ })).toBeDefined()
  await ui.press({ key: 'nivel-medio' })
  expect(textoDe(await ui.drawn())).toContain('▸ Medio')
  expect(await ui.find({ type: 'Text', text: /nemotron-super-ollama/ })).toBeDefined()
  await ui.unmount()
})

test('la lista dice la fecha una sola vez y nombra las vías gratis sin repetir', async () => {
  expect(lineaMedida({ metrica: 'Elo de LMArena, publicado el 2026-10-15', fecha_dato: '2026-10-15', independiente: true })).toEqual(
    'Medida: Elo de LMArena, publicado el 2026-10-15 · fuente independiente',
  )
  expect(lineaMedida({ metrica: 'SWE-bench', fecha_dato: '2026-10-01', independiente: false })).toEqual(
    'Medida: SWE-bench · 2026-10-01 · cifras del fabricante',
  )
  expect(textoGratis([{ via: 'openrouter' }, { via: 'ollama-cloud' }, { via: 'openrouter' }])).toEqual('gratis: OpenRouter, Ollama')
})

test('pulsar un modelo lo fija como primero de su nivel', async ($, on) => {
  const llamadas: { url: string; body?: string }[] = []
  on('http.fetch', ($2, e) => {
    llamadas.push({ url: e.url, ...(e.init?.body === undefined ? {} : { body: e.init.body }) })

    return ok(MUESTRA_JSON)
  })
  await $.command.run({ command: 'modelos', args: 'estado' } as never)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'm-gpt-oss-120b-ollama' })
  await ui.unmount()
  const fijar = llamadas.find(l => l.url.endsWith('/_libre/fijar'))
  expect(fijar).toBeDefined()
  expect(JSON.parse(fijar?.body ?? '{}')).toEqual({ nivel: 'dificil', modelo: 'gpt-oss-120b-ollama' })
})

test('la herramienta consultar manda la tarea al nivel pedido y dice quién contestó', async ($, on) => {
  const cuerpos: unknown[] = []
  on('http.fetch', ($2, e) => {
    if (e.url.endsWith('/_libre/estado')) return ok(MUESTRA_JSON)
    cuerpos.push(JSON.parse(e.init?.body ?? '{}'))

    return ok(JSON.stringify({ content: [{ type: 'text', text: 'Respuesta de prueba' }] }), {
      'x-libre-modelo': 'gpt-oss-20b-ollama',
      'x-libre-proveedor': 'ollama',
      'x-libre-nivel': 'rapido',
    })
  })
  const r = (await $.tool.call({ tool: 'mcp__modelos__consultar', tarea: 'Resume esto', nivel: 'rapido' } as never)) as { result?: string }
  expect(String(r.result)).toContain('Respuesta de prueba')
  expect(String(r.result)).toContain('contestó gpt-oss-20b-ollama (ollama), nivel rapido')
  const enviado = cuerpos[0] as { model: string; messages: { content: string }[] }
  expect(enviado.model).toBe('libre/rapido')
  expect(enviado.messages[0]?.content).toBe('Resume esto')
})

test('agente_libre en lectura quita de verdad las herramientas que escriben o ejecutan', async ($, on) => {
  const lanzadas: (readonly string[])[] = []
  on('process.run', ($2, e) => {
    lanzadas.push(e.argv)

    return salida('Resultado del agente\n')
  })
  const lectura = (await $.tool.call({ tool: 'mcp__modelos__agente_libre', tarea: 'Mira el repo', nivel: 'dificil' } as never)) as { result?: string }
  expect(String(lectura.result)).toContain('Resultado del agente')
  const a = lanzadas[0] ?? []
  expect(a).toContain('opus')
  // --tools es lo que quita herramientas; --allowedTools solo añadiría permisos a las que quedan
  expect(a[a.indexOf('--tools') + 1]).toBe('Read,Glob,Grep,WebFetch,WebSearch')
  expect(a[a.indexOf('--allowedTools') + 1]).toBe('Read,Glob,Grep,WebFetch,WebSearch')

  await $.tool.call({ tool: 'mcp__modelos__agente_libre', tarea: 'Arregla', nivel: 'medio', permisos: 'edicion' } as never)
  const b = lanzadas[1] ?? []
  expect(b).toContain('sonnet')
  expect(b[b.indexOf('--tools') + 1]).toBe('Read,Glob,Grep,WebFetch,WebSearch,Edit,Write,Bash')
})

test('una tarea que empieza por guion no puede colarse como opción de claude', async ($, on) => {
  const lanzadas: (readonly string[])[] = []
  on('process.run', ($2, e) => {
    lanzadas.push(e.argv)

    return salida('ok')
  })
  await $.tool.call({ tool: 'mcp__modelos__agente_libre', tarea: '--dangerously-skip-permissions haz algo' } as never)
  const a = lanzadas[0] ?? []
  expect(a[a.indexOf('-p') + 1]).toBe('Tarea: --dangerously-skip-permissions haz algo')
})

// ---------------------------------------------------------------------------- reparto de agentes (agent.spawn)

const arranque = (subagentType: string, model?: string, descripcion = 'Buscar', extra: Partial<AgentSpawnInput> = {}): AgentSpawnInput => ({
  tool_use_id: `tu-${subagentType}-${descripcion}`,
  prompt: 'Haz esto',
  description: descripcion,
  subagentType,
  provider: { plugin: 'engine', tier: 'core' } as AgentSpawnInput['provider'],
  parentModel: 'claude-opus-5-5',
  background: true,
  fork: false,
  ...(model === undefined ? {} : { model }),
  ...extra,
})

const SALUD = JSON.stringify({ ok: true, app: 'modelos-libres', modo: 'libre', version: '0.2.0' })

/** Un «cerebro» de mentira que publica su historial, para que el mod lo lea con $.state.get como lo haría con el de verdad. */
const cerebroFalso = {
  name: 'cerebro',
  tier: 'prepend' as const,
  register: (on: Parameters<Register>[0]) => {
    // Como el cerebro de verdad: anota antes de que el mod mire, y el mod ve la anotación al repartir.
    on('agent.spawn', async ($, e, next) => {
      await $.state.set({ plugin: 'cerebro', key: 'historial' } as const, [
        { quien: 'agente', modelo: 'sonnet', categoria: 'investigar', texto: 'Buscar fuentes web' },
        { quien: 'agente', modelo: 'haiku', categoria: 'mecanico', texto: 'Listar los archivos' },
        { quien: 'agente', modelo: 'sonnet', categoria: 'investigar', texto: 'Investigar en la web qué dicen los estu…' },
        { quien: 'agente', modelo: 'sonnet', categoria: 'codigo', texto: 'Arreglar el bug' },
        { quien: 'agente', modelo: 'opus', categoria: 'pensar', texto: 'Decidir la ruta' },
        { quien: 'agente', modelo: 'sonnet', categoria: 'codigo_largo', texto: 'Escribir largo' },
        { quien: 'agente', modelo: 'sonnet', categoria: 'investigar', texto: 'Revisar el diff' },
        { quien: 'agente', modelo: 'sonnet', categoria: 'investigar', texto: 'Probar la app' },
        { quien: 'agente', modelo: 'sonnet', categoria: 'investigar', texto: 'Buscar' },
      ] as never)

      return next(e)
    })
  },
}
const CON_CEREBRO = { plugins: [cerebroFalso] } as const

/** Sesión por el router y con el router vivo (o como diga `salud`). Devuelve el modelo que llegó a cada agente. */
const montar = (on: Parameters<typeof mock.env>[0], salud: () => unknown = () => ok(SALUD)) => {
  const vistos: (string | undefined)[] = []
  on('agent.spawn', (_$, e) => {
    vistos.push(e.model)

    return { model: e.model ?? 'x', agentId: `ag-${vistos.length}` }
  })
  mock.env(on, { ANTHROPIC_BASE_URL: URL_ROUTER })
  const reloj = mock.clock(on)
  on('http.fetch', () => salud() as never)

  return { vistos, reloj }
}

test('nivelLibreDe: Explore a medio; investigar a medio; mecanico a rapido; el resto se queda con Claude', () => {
  expect(nivelLibreDe('Explore', null, 'claude-haiku-5-5')).toBe('libre/medio')
  expect(nivelLibreDe('Explore', null)).toBe('libre/medio')
  expect(nivelLibreDe('investigador', null, 'claude-sonnet-5-5')).toBe('libre/medio')
  expect(nivelLibreDe('investigador', 'codigo', 'claude-opus-5-5')).toBe('libre/medio')
  expect(nivelLibreDe('investigador', null)).toBe('libre/medio')
  expect(nivelLibreDe('general-purpose', 'investigar', 'claude-sonnet-5-5')).toBe('libre/medio')
  expect(nivelLibreDe('general-purpose', 'mecanico', 'claude-haiku-5-5')).toBe('libre/rapido')
  for (const c of ['codigo', 'codigo_largo', 'pensar', 'maxima', 'documentos', 'planificar', 'fijado']) {
    expect(nivelLibreDe('general-purpose', c, 'claude-sonnet-5-5')).toBeNull()
  }
  expect(nivelLibreDe('general-purpose', null, 'claude-sonnet-5-5')).toBeNull()
  expect(nivelLibreDe('general-purpose', undefined, 'claude-sonnet-5-5')).toBeNull()
  // los tipos que escriben, juzgan o heredan el hilo nunca salen, ni con categoría investigar
  for (const t of ['constructor', 'fiscal', 'revisor', 'probador', 'abogado', 'interprete', 'Plan', 'fork', 'claude-code-guide', 'statusline-setup']) {
    expect(nivelLibreDe(t, 'investigar', 'claude-sonnet-5-5')).toBeNull()
    expect(nivelLibreDe(t, 'mecanico', 'claude-haiku-5-5')).toBeNull()
  }
  // un modelo pedido que no es de la familia Claude, o ya libre, no se toca
  expect(nivelLibreDe('general-purpose', 'investigar', 'libre/medio')).toBeNull()
  expect(nivelLibreDe('general-purpose', 'investigar', 'gpt-oss-120b-ollama')).toBeNull()
})

test('investigador va a medio con sonnet fijado o sin modelo; constructor con sonnet y abogado sin modelo no se tocan', CON_CEREBRO, async ($, on) => {
  const { vistos } = montar(on)
  await $.agent.spawn(arranque('investigador', 'claude-sonnet-5-5', 'Algo sin categoría'))
  await $.agent.spawn(arranque('investigador', undefined, 'Algo sin categoría'))
  await $.agent.spawn(arranque('investigador', 'claude-opus-5-5', 'Arreglar el bug'))
  await $.agent.spawn(arranque('investigador', 'gpt-oss-120b-ollama', 'Algo sin categoría'))
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5', 'Buscar fuentes web'))
  await $.agent.spawn(arranque('abogado', undefined, 'Buscar fuentes web'))
  expect(vistos).toEqual(['libre/medio', 'libre/medio', 'libre/medio', 'gpt-oss-120b-ollama', 'claude-sonnet-5-5', undefined])
})

test('en una sesión por el router: investigar sale a medio, mecanico a rapido y Explore a medio', CON_CEREBRO, async ($, on) => {
  const { vistos } = montar(on)
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', 'Buscar fuentes web'))
  await $.agent.spawn(arranque('general-purpose', 'claude-haiku-5-5', 'Listar los archivos'))
  await $.agent.spawn(arranque('Explore', 'claude-haiku-5-5', 'Mirar el repo'))
  expect(vistos).toEqual(['libre/medio', 'libre/rapido', 'libre/medio'])
})

test('código, pensar, sin categoría y los tipos constructor, fiscal, revisor, probador, abogado e intérprete no se tocan', CON_CEREBRO, async ($, on) => {
  const { vistos } = montar(on)
  const casos: [string, string, string, Partial<AgentSpawnInput>?][] = [
    ['general-purpose', 'claude-sonnet-5-5', 'Arreglar el bug'],
    ['general-purpose', 'claude-opus-5-5', 'Decidir la ruta'],
    ['general-purpose', 'claude-sonnet-5-5', 'Escribir largo'],
    ['general-purpose', 'claude-sonnet-5-5', 'Algo sin categoría'],
    ['revisor', 'claude-sonnet-5-5', 'Revisar el diff'],
    ['fiscal', 'claude-opus-5-5', 'Revisar el diff'],
    ['constructor', 'claude-sonnet-5-5', 'Probar la app'],
    ['probador', 'claude-sonnet-5-5', 'Probar la app'],
    ['abogado', 'claude-opus-5-5', 'Probar la app'],
    ['interprete', 'claude-sonnet-5-5', 'Probar la app'],
    ['Plan', 'claude-opus-5-5', 'Probar la app'],
    ['claude-code-guide', 'claude-haiku-5-5', 'Probar la app'],
    ['statusline-setup', 'claude-sonnet-5-5', 'Probar la app'],
    ['general-purpose', 'claude-sonnet-5-5', 'Probar la app', { fork: true }],
  ]
  for (const [tipo, modelo, desc, extra] of casos) await $.agent.spawn(arranque(tipo, modelo, desc, extra))
  expect(vistos).toEqual(casos.map(c => c[1]))
})

test('la descripción larga empareja con la fila de cerebro, que la guarda cortada a 40', CON_CEREBRO, async ($, on) => {
  const larga = 'Investigar en la web qué dicen los estudios sobre el tema pedido'
  expect(`${larga.slice(0, 39)}…`).toBe('Investigar en la web qué dicen los estu…')
  const { vistos } = montar(on)
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', larga))
  expect(vistos).toEqual(['libre/medio'])
})

test('sin cerebro (sin historial), el agente sigue con Claude', async ($, on) => {
  const { vistos } = montar(on)
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', 'Buscar fuentes web'))
  expect(vistos).toEqual(['claude-sonnet-5-5'])
})

test('si la sesión va directa a Anthropic, el mod no reparte', CON_CEREBRO, async ($, on) => {
  const vistos: (string | undefined)[] = []
  on('agent.spawn', (_$, e) => {
    vistos.push(e.model)

    return { model: e.model ?? 'x', agentId: `ag-${vistos.length}` }
  })
  mock.env(on, {})
  mock.clock(on)
  on('http.fetch', () => ok(SALUD))
  await $.agent.spawn(arranque('Explore', 'claude-haiku-5-5'))
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', 'Buscar'))
  expect(vistos).toEqual(['claude-haiku-5-5', 'claude-sonnet-5-5'])
})

test('si leer el entorno falla, el agente sigue con su modelo y no se rompe', async ($, on) => {
  const vistos: (string | undefined)[] = []
  on('agent.spawn', (_$, e) => {
    vistos.push(e.model)

    return { model: e.model ?? 'x', agentId: `ag-${vistos.length}` }
  })
  on('env.get', () => {
    throw new Error('sin entorno')
  })
  await $.agent.spawn(arranque('Explore', 'claude-haiku-5-5'))
  expect(vistos).toEqual(['claude-haiku-5-5'])
})

test('con el router parado o que no es el nuestro, el agente sale por Claude sin reescribir', CON_CEREBRO, async ($, on) => {
  let respuesta: () => unknown = () => {
    throw new Error('conexión rechazada')
  }
  const { vistos } = montar(on, () => respuesta())
  await $.agent.spawn(arranque('Explore', 'claude-haiku-5-5')) // no responde
  respuesta = () => ({ value: { status: 503, ok: false, headers: {}, text: '' } })
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', 'Buscar')) // error del servidor
  respuesta = () => ok(JSON.stringify({ ok: true, app: 'otro-programa' }))
  await $.agent.spawn(arranque('Explore', 'claude-haiku-5-5')) // otro programa en el puerto
  respuesta = () => ok(SALUD)
  await $.agent.spawn(arranque('general-purpose', 'claude-sonnet-5-5', 'Buscar')) // router vivo
  expect(vistos).toEqual(['claude-haiku-5-5', 'claude-sonnet-5-5', 'claude-haiku-5-5', 'libre/medio'])
})

test('si el router no contesta en 1 s, el agente sale por Claude', CON_CEREBRO, async ($, on) => {
  const { vistos, reloj } = montar(on, () => new Promise(() => undefined))
  const lanzado = $.agent.spawn(arranque('Explore', 'claude-haiku-5-5'))
  await reloj.advance(1000)
  await lanzado
  expect(vistos).toEqual(['claude-haiku-5-5'])
})

test('un agente que va a gratis recibe el recordatorio de citar cada dato con su enlace; uno de Claude no', CON_CEREBRO, async ($, on) => {
  const prompts: string[] = []
  on('agent.spawn', (_$, e) => {
    prompts.push(e.prompt)

    return { model: e.model ?? 'x', agentId: `ag-${prompts.length}` }
  })
  mock.env(on, { ANTHROPIC_BASE_URL: URL_ROUTER })
  mock.clock(on)
  on('http.fetch', () => ok(SALUD) as never)
  await $.agent.spawn(arranque('investigador', 'claude-sonnet-5-5', 'Algo sin categoría'))
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5', 'Buscar fuentes web'))
  expect(prompts[0]?.startsWith('Haz esto')).toBe(true)
  expect(prompts[0]).toContain(RECORDATORIO_LIBRE)
  expect(prompts[1]).toBe('Haz esto')
})

// ---------------------------------------------------------------------------- esta sesión por el router, sin otra terminal

/** Un entorno que se puede leer y escribir, como el del proceso: $.env.set cambia lo que lee $.env.get. */
const entorno = (on: Parameters<typeof mock.env>[0], inicial: Record<string, string> = {}) => {
  const vars: Record<string, string | undefined> = { ...inicial }
  on('env.get', (_$, e) => ({ value: vars[e.name] }) as never)
  on('env.set', (_$, e) => {
    vars[e.name] = e.value

    return { value: {} } as never
  })

  return vars
}

/** Un almacén que se puede mirar desde la prueba. */
const almacen = (on: Parameters<typeof mock.env>[0]) => {
  const datos: Record<string, unknown> = {}
  on('store.get', (_$, e) => ({ value: datos[(e as { key: string }).key] }) as never)
  on('store.set', (_$, e) => {
    const x = e as { key: string; value: unknown }
    datos[x.key] = x.value

    return { value: {} } as never
  })

  return datos
}

const pasoFalso = (vistos: string[]) => async function* (_$: unknown, e: { turnId: string; index: number; model: string }) {
  vistos.push(e.model)

  return { turnId: e.turnId, index: e.index, answer: 'ok', toolUses: [], stopReason: 'end_turn', usage: null } as never
}

const texto = (r: unknown) => String((r as { text?: string }).text)

test('/modelos aqui pasa esta sesión al router; si el router cae, la petición siguiente sale directa y el agente gratis sigue en Sonnet', async ($, on) => {
  const vars = entorno(on)
  almacen(on)
  mock.clock(on)
  let vivo = true
  on('http.fetch', () => {
    if (!vivo) throw new Error('conexión rechazada')

    return ok(SALUD) as never
  })
  const vistos: string[] = []
  on('turn.step', pasoFalso(vistos) as never)
  expect(texto(await $.command.run({ command: 'modelos', args: 'aqui' } as never))).toContain('pasa ahora por el router')
  expect(vars.ANTHROPIC_BASE_URL).toBe(URL_ROUTER)
  expect(vars.ENABLE_TOOL_SEARCH).toBe('true')
  for await (const _ of $.turn.step({ turnId: 't1', index: 0, model: 'claude-opus-5-5', messageCount: 2 })) void _
  for await (const _ of $.turn.step({ turnId: 't2', index: 0, model: 'libre/medio', messageCount: 2, agentId: 'ag-1' })) void _
  expect(vars.ANTHROPIC_BASE_URL).toBe(URL_ROUTER)
  vivo = false
  for await (const _ of $.turn.step({ turnId: 't2', index: 1, model: 'libre/medio', messageCount: 4, agentId: 'ag-1' })) void _
  for await (const _ of $.turn.step({ turnId: 't1', index: 1, model: 'claude-opus-5-5', messageCount: 4 })) void _
  expect(vistos).toEqual(['claude-opus-5-5', 'libre/medio', 'claude-sonnet-5-5', 'claude-opus-5-5'])
  expect(vars.ANTHROPIC_BASE_URL).toBeUndefined()
})

test('con el router parado, /modelos aqui lo dice y la sesión sigue directa', async ($, on) => {
  const vars = entorno(on)
  almacen(on)
  mock.clock(on)
  on('http.fetch', () => {
    throw new Error('conexión rechazada')
  })
  expect(texto(await $.command.run({ command: 'modelos', args: 'aqui' } as never))).toContain('no responde')
  expect(vars.ANTHROPIC_BASE_URL).toBeUndefined()
})

test('/modelos directo devuelve la sesión a Anthropic y lo recuerda; /modelos aqui lo deshace', async ($, on) => {
  const vars = entorno(on)
  const datos = almacen(on)
  mock.clock(on)
  on('http.fetch', () => ok(SALUD) as never)
  await $.command.run({ command: 'modelos', args: 'aqui' } as never)
  expect(texto(await $.command.run({ command: 'modelos', args: 'directo' } as never))).toContain('directa a tu cuenta')
  expect(vars.ANTHROPIC_BASE_URL).toBeUndefined()
  expect(datos.aqui).toBe(false)
  await $.command.run({ command: 'modelos', args: 'aquí' } as never)
  expect(vars.ANTHROPIC_BASE_URL).toBe(URL_ROUTER)
  expect(datos.aqui).toBe(true)
})

test('una sesión que abrió claude-libre, o que va por otra pasarela, no se toca', async ($, on) => {
  const vars = entorno(on, { ANTHROPIC_BASE_URL: URL_ROUTER })
  almacen(on)
  mock.clock(on)
  on('http.fetch', () => {
    throw new Error('conexión rechazada')
  })
  const vistos: string[] = []
  on('turn.step', pasoFalso(vistos) as never)
  expect(texto(await $.command.run({ command: 'modelos', args: 'directo' } as never))).toContain('la abrió claude-libre')
  for await (const _ of $.turn.step({ turnId: 't1', index: 0, model: 'libre/medio', messageCount: 2 })) void _
  expect(vars.ANTHROPIC_BASE_URL).toBe(URL_ROUTER)
  expect(vistos).toEqual(['libre/medio'])
  vars.ANTHROPIC_BASE_URL = 'https://pasarela.empresa.example'
  expect(texto(await $.command.run({ command: 'modelos', args: 'aqui' } as never))).toContain('otra pasarela')
  expect(vars.ANTHROPIC_BASE_URL).toBe('https://pasarela.empresa.example')
})

// ---------------------------------------------------------------------------- modo free

test('nivelLibreDe con el modo free: cada tipo y cada categoría a su nivel; casa, fable y no-Claude se quedan', () => {
  for (const t of ['Plan', 'fork', 'claude-code-guide', 'statusline-setup']) expect(nivelLibreDe(t, 'codigo', 'claude-sonnet-5-5', true)).toBeNull()
  expect(nivelLibreDe('general-purpose', 'planificar', 'claude-fable-5-1', true)).toBeNull()
  expect(nivelLibreDe('constructor', 'codigo', 'gpt-oss-120b-ollama', true)).toBeNull()
  expect(nivelLibreDe('constructor', null, 'claude-sonnet-5-5', true)).toBe('libre/codigo')
  expect(nivelLibreDe('investigador', 'codigo', undefined, true)).toBe('libre/investigar')
  for (const t of ['abogado', 'revisor', 'probador', 'fiscal', 'interprete']) expect(nivelLibreDe(t, null, 'claude-opus-5-5', true)).toBe('libre/razonar')
  expect(nivelLibreDe('Explore', null, 'claude-haiku-5-5', true)).toBe('libre/medio')
  const porCategoria: [string | null, string | null][] = [
    ['codigo', 'libre/codigo'], ['codigo_largo', 'libre/codigo'], ['investigar', 'libre/investigar'], ['pensar', 'libre/razonar'],
    ['planificar', 'libre/razonar'], ['mecanico', 'libre/rapido'], ['maxima', null], ['documentos', 'libre/medio'], [null, 'libre/medio'],
  ]
  for (const [c, nivel] of porCategoria) expect(nivelLibreDe('general-purpose', c, 'claude-sonnet-5-5', true)).toBe(nivel)
  // sin el modo, el constructor sigue en Claude como siempre
  expect(nivelLibreDe('constructor', 'codigo', 'claude-sonnet-5-5')).toBeNull()
})

test('/modelos free on reparte constructor a codigo, revisor a razonar e investigador a investigar; Plan y fable siguen en Claude; estado los cuenta', CON_CEREBRO, async ($, on) => {
  const { vistos } = montar(on)
  expect(texto(await $.command.run({ command: 'modelos', args: 'free on' } as never))).toContain('Modo free encendido (esta tarea)')
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5', 'Arreglar el bug'))
  await $.agent.spawn(arranque('revisor', 'claude-opus-5-5', 'Revisar el diff'))
  await $.agent.spawn(arranque('investigador', undefined, 'Buscar'))
  await $.agent.spawn(arranque('Plan', 'claude-opus-5-5', 'Decidir la ruta'))
  await $.agent.spawn(arranque('general-purpose', 'claude-fable-5-1', 'Decidir la ruta'))
  expect(vistos).toEqual(['libre/codigo', 'libre/razonar', 'libre/investigar', 'claude-opus-5-5', 'claude-fable-5-1'])
  const estado = texto(await $.command.run({ command: 'modelos', args: 'free estado' } as never))
  expect(estado).toContain('1 a libre/codigo')
  expect(estado).toContain('1 a libre/razonar')
})

test('/modelos free off devuelve el reparto de siempre y dice cuántos salieron gratis', CON_CEREBRO, async ($, on) => {
  const { vistos } = montar(on)
  await $.command.run({ command: 'modelos', args: 'free on sesion' } as never)
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5', 'Arreglar el bug'))
  expect(texto(await $.command.run({ command: 'modelos', args: 'free off' } as never))).toContain('1 a libre/codigo')
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5', 'Arreglar el bug'))
  expect(vistos).toEqual(['libre/codigo', 'claude-sonnet-5-5'])
  expect(texto(await $.command.run({ command: 'modelos', args: 'free estado' } as never))).toContain('Modo free apagado')
})

test('el modo free deja apuntado su estado para que el semáforo no frene a los agentes gratis', CON_CEREBRO, async ($, on) => {
  montar(on)
  const escrito: { ruta: string; valor: { activo: boolean; ambito?: string } }[] = []
  on('fs.write', (_$, e) => {
    escrito.push({ ruta: e.path, valor: JSON.parse(e.text) })

    return { value: undefined } as never
  })
  await $.command.run({ command: 'modelos', args: 'free on sesion' } as never)
  await $.command.run({ command: 'modelos', args: 'free off' } as never)
  const ruta = '__HOME__/.claude/semaforo/modo_free.json'
  expect(escrito.map(w => w.ruta.replaceAll('\\', '/'))).toEqual([ruta, ruta])
  expect(escrito.map(w => [w.valor.activo, w.valor.ambito])).toEqual([[true, 'sesion'], [false, undefined]])
})

test('un modo free de tarea con más de 4 h se apaga solo y el agente sigue en Claude', CON_CEREBRO, async ($, on) => {
  const { vistos, reloj } = montar(on)
  await $.command.run({ command: 'modelos', args: 'free on' } as never)
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5', 'Arreglar el bug'))
  await reloj.advance(5 * 60 * 60 * 1000)
  await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5', 'Arreglar el bug'))
  expect(vistos).toEqual(['libre/codigo', 'claude-sonnet-5-5'])
  expect(texto(await $.command.run({ command: 'modelos', args: 'free estado' } as never))).toContain('Modo free apagado')
})

test('con la sesión directa a Anthropic, /modelos free on avisa de que los agentes seguirán en Claude', async ($, on) => {
  mock.env(on, {})
  mock.clock(on)
  on('http.fetch', () => ok(SALUD))
  expect(texto(await $.command.run({ command: 'modelos', args: 'free on' } as never))).toContain('no pasa por el router')
})

test('al pasar por el router no pisa un ENABLE_TOOL_SEARCH que el usuario ya puso', async ($, on) => {
  const vars = entorno(on, { ENABLE_TOOL_SEARCH: 'false' })
  almacen(on)
  mock.clock(on)
  on('http.fetch', () => ok(SALUD) as never)
  await $.command.run({ command: 'modelos', args: 'aqui' } as never)
  expect(vars.ANTHROPIC_BASE_URL).toBe(URL_ROUTER)
  expect(vars.ENABLE_TOOL_SEARCH).toBe('false')
})

// ---------------------------------------------------------------------------- agente freebuff (siempre gratis)

/** Como montar, pero con el entorno a la vista y guardando también el encargo que llega a cada agente. */
const montarFb = (on: Parameters<typeof mock.env>[0], inicial: Record<string, string> = { ANTHROPIC_BASE_URL: URL_ROUTER }) => {
  const vistos: (string | undefined)[] = []
  const encargos: string[] = []
  on('agent.spawn', (_$, e) => {
    vistos.push(e.model)
    encargos.push(e.prompt)

    return { model: e.model ?? 'x', agentId: `fb-${vistos.length}` }
  })
  const vars = entorno(on, inicial)
  almacen(on)
  mock.clock(on)

  return { vistos, encargos, vars }
}

test('freebuff con el modo free apagado sale por libre/rapido, con el recordatorio libre', CON_CEREBRO, async ($, on) => {
  const { vistos, encargos } = montarFb(on)
  on('http.fetch', () => ok(SALUD) as never)
  await $.agent.spawn(arranque('freebuff', undefined, 'Arreglar el bug'))
  await $.agent.spawn(arranque('freebuff', 'claude-haiku-5-5', 'Buscar'))
  expect(vistos).toEqual(['libre/rapido', 'libre/rapido'])
  expect(encargos[0]).toContain(RECORDATORIO_LIBRE)
})

test('freebuff con el modo free encendido sigue en libre/rapido (no medio ni codigo)', CON_CEREBRO, async ($, on) => {
  const { vistos } = montarFb(on)
  on('http.fetch', () => ok(SALUD) as never)
  await $.command.run({ command: 'modelos', args: 'free on' } as never)
  await $.agent.spawn(arranque('freebuff', undefined, 'Algo sin categoría'))
  await $.agent.spawn(arranque('freebuff', 'claude-sonnet-5-5', 'Arreglar el bug'))
  expect(vistos).toEqual(['libre/rapido', 'libre/rapido'])
})

test('freebuff con fable u opus pedido sale igual por libre/rapido, con free apagado y encendido', CON_CEREBRO, async ($, on) => {
  const { vistos } = montarFb(on)
  on('http.fetch', () => ok(SALUD) as never)
  await $.agent.spawn(arranque('freebuff', 'fable', 'Decidir la ruta'))
  await $.agent.spawn(arranque('freebuff', 'claude-opus-5-5', 'Decidir la ruta'))
  await $.command.run({ command: 'modelos', args: 'free on' } as never)
  await $.agent.spawn(arranque('freebuff', 'claude-fable-5-1', 'Decidir la ruta'))
  await $.agent.spawn(arranque('freebuff', 'opus', 'Decidir la ruta'))
  expect(vistos).toEqual(['libre/rapido', 'libre/rapido', 'libre/rapido', 'libre/rapido'])
})

test('freebuff sin router no se lanza por Claude: la sesión directa, otra pasarela o el router caído lo rechazan con un mensaje claro', CON_CEREBRO, async ($, on) => {
  const { vistos, vars } = montarFb(on, {})
  let vivo = true
  on('http.fetch', () => {
    if (!vivo) throw new Error('conexión rechazada')

    return ok(SALUD) as never
  })
  // sesión directa a Anthropic
  const r1 = await $.agent.spawn(arranque('freebuff', 'claude-sonnet-5-5', 'Arreglar el bug'))
  expect(r1.deny).toContain('freebuff necesita el router de modelos gratis')
  expect(r1.deny).toContain('/modelos aqui')
  // otra pasarela
  vars.ANTHROPIC_BASE_URL = 'https://pasarela.empresa.example'
  const r2 = await $.agent.spawn(arranque('freebuff', undefined, 'Arreglar el bug'))
  expect(r2.deny).toContain('freebuff necesita el router')
  // el router de la sesión no responde
  vars.ANTHROPIC_BASE_URL = URL_ROUTER
  vivo = false
  const r3 = await $.agent.spawn(arranque('freebuff', 'fable', 'Arreglar el bug'))
  expect(r3.deny).toContain('freebuff necesita el router')
  // ninguno llegó a lanzarse, así que ningún modelo de Claude
  expect(vistos).toEqual([])
  // el resto del reparto sigue igual: un Explore sin router se queda con Claude
  await $.agent.spawn(arranque('Explore', 'claude-haiku-5-5', 'Mirar el repo'))
  expect(vistos).toEqual(['claude-haiku-5-5'])
})

test('freebuff en un paso sin base URL no cae a Sonnet: contesta con un error claro; otro agente libre sí sigue en Sonnet', CON_CEREBRO, async ($, on) => {
  const { vars } = montarFb(on)
  on('http.fetch', () => ok(SALUD) as never)
  const pasos: string[] = []
  on('turn.step', pasoFalso(pasos) as never)
  const r = await $.agent.spawn(arranque('freebuff', undefined, 'Arreglar el bug'))
  expect(r.agentId).toBe('fb-1')
  await $.agent.spawn(arranque('Explore', 'claude-haiku-5-5', 'Mirar el repo'))
  delete vars.ANTHROPIC_BASE_URL
  const trozos: unknown[] = []
  const flujo = $.turn.step({ turnId: 't9', index: 0, model: 'libre/rapido', messageCount: 2, agentId: 'fb-1' })
  for await (const c of flujo) trozos.push(c)
  for await (const _ of $.turn.step({ turnId: 't10', index: 0, model: 'libre/medio', messageCount: 2, agentId: 'fb-2' })) void _
  // el paso de freebuff no llegó a ninguna petición; el del Explore sí, por Sonnet
  expect(pasos).toEqual(['claude-sonnet-5-5'])
  expect(pasos).not.toContain('libre/rapido')
  expect(JSON.stringify(trozos)).toContain('freebuff necesita el router de modelos gratis')
})

/** Un mod «freebuff» de mentira que, como el de verdad con /freebuff on, pasa el constructor al agente freebuff en libre/rapido. */
const freebuffFalso = (tier: 'prepend' | 'append') => ({
  name: `freebuff-${tier}`,
  tier,
  register: (on: Parameters<Register>[0]) => {
    on('agent.spawn', async ($, e, next) =>
      e.subagentType === 'constructor' ? next({ ...e, subagentType: 'freebuff', model: 'libre/rapido' }) : next(e))
  },
})

for (const tier of ['prepend', 'append'] as const) {
  test(`freebuff reescrito por otro mod (${tier === 'prepend' ? 'antes' : 'después'} de modelos) tampoco cae a Sonnet sin base URL`, { plugins: [cerebroFalso, freebuffFalso(tier)] }, async ($, on) => {
    // el «motor»: lanza el agente con el tipo que dejaron los hooks y lo lista como $.agent.list()
    const lanzados: { id: string; type: string; model?: string }[] = []
    on('agent.spawn', (_$, e) => {
      const id = `fbx-${tier}-${lanzados.length + 1}`
      lanzados.push({ id, type: e.subagentType, model: e.model })

      return { model: e.model ?? 'x', agentId: id }
    })
    on('agent.list', () => ({ value: lanzados.map(a => ({ id: a.id, type: a.type, description: 'x', status: 'running' })) }) as never)
    const vars = entorno(on, { ANTHROPIC_BASE_URL: URL_ROUTER })
    almacen(on)
    mock.clock(on)
    on('http.fetch', () => ok(SALUD) as never)
    const pasos: string[] = []
    on('turn.step', pasoFalso(pasos) as never)
    const r = await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5', 'Arreglar el bug'))
    expect(lanzados[0]).toEqual({ id: r.agentId, type: 'freebuff', model: 'libre/rapido' })
    delete vars.ANTHROPIC_BASE_URL
    const trozos: unknown[] = []
    for await (const c of $.turn.step({ turnId: 't1', index: 0, model: 'libre/rapido', messageCount: 2, agentId: r.agentId })) trozos.push(c)
    expect(pasos).toEqual([])
    expect(pasos).not.toContain('claude-sonnet-5-5')
    expect(JSON.stringify(trozos)).toContain('freebuff necesita el router de modelos gratis')
  })
}

test('freebuff con un paso de Claude (el respaldo del motor tras un 429 del router) no hace la petición; los demás agentes sí', { plugins: [cerebroFalso, freebuffFalso('append')] }, async ($, on) => {
  const lanzados: { id: string; type: string }[] = []
  on('agent.spawn', (_$, e) => {
    const id = `fbs-${lanzados.length + 1}`
    lanzados.push({ id, type: e.subagentType })

    return { model: e.model ?? 'x', agentId: id }
  })
  on('agent.list', () => ({ value: lanzados.map(a => ({ id: a.id, type: a.type, description: 'x', status: 'running' })) }) as never)
  entorno(on, { ANTHROPIC_BASE_URL: URL_ROUTER })
  almacen(on)
  mock.clock(on)
  on('http.fetch', () => ok(SALUD) as never)
  const pasos: string[] = []
  on('turn.step', pasoFalso(pasos) as never)
  // uno lanzado por este mod, otro reescrito por el mod freebuff después de este, y un Explore cualquiera
  const a = await $.agent.spawn(arranque('freebuff', undefined, 'Arreglar el bug'))
  const b = await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5', 'Arreglar el bug'))
  const c = await $.agent.spawn(arranque('Explore', 'claude-haiku-5-5', 'Mirar el repo'))
  const trozos: unknown[] = []
  for (const [i, id] of [a.agentId, b.agentId].entries()) {
    for (const modelo of ['claude-sonnet-5-5', 'claude-opus-5-5', 'haiku']) {
      for await (const t of $.turn.step({ turnId: `t${i}`, index: 0, model: modelo, messageCount: 2, agentId: id })) trozos.push(t)
    }
  }
  expect(pasos).toEqual([])
  expect(JSON.stringify(trozos)).toContain('freebuff: el router no tiene modelo gratis rápido libre ahora')
  // con su modelo libre, el paso de freebuff sí sale (por el router); un Explore con Claude, también
  for await (const _ of $.turn.step({ turnId: 't5', index: 0, model: 'libre/rapido', messageCount: 2, agentId: a.agentId })) void _
  for await (const _ of $.turn.step({ turnId: 't6', index: 0, model: 'claude-sonnet-5-5', messageCount: 2, agentId: c.agentId })) void _
  for await (const _ of $.turn.step({ turnId: 't7', index: 0, model: 'claude-opus-5-5', messageCount: 2 })) void _
  expect(pasos).toEqual(['libre/rapido', 'claude-sonnet-5-5', 'claude-opus-5-5'])
})

// ---------------------------------------------------------------------------- orden del catálogo (potencia o fiable)

/** Un catálogo en memoria: el mod lo lee y lo reescribe como haría con el del proyecto. */
const catalogoEnMemoria = (on: Parameters<typeof mock.env>[0], inicial: unknown) => {
  let vivo = `${JSON.stringify(inicial, null, 2)}\n`
  const escrituras: { ruta: string; texto: string }[] = []
  on('fs.read', () => ({ value: vivo }) as never)
  on('fs.write', (_$, e) => {
    vivo = e.text
    escrituras.push({ ruta: e.path, texto: e.text })

    return { value: undefined } as never
  })

  return escrituras
}

test('/modelos orden potencia y fiable cambian solo config.orden y reescriben el catálogo con 2 espacios', async ($, on) => {
  entorno(on, { MODELOS_CATALOGO: 'C:/temporal/catalogo.json' })
  const inicial = { version: 2, config: { orden: 'fiable', timeout_s: 300 }, nota: 'ojo', niveles: { codigo: ['a'] } }
  const escrituras = catalogoEnMemoria(on, inicial)
  expect(texto(await $.command.run({ command: 'modelos', args: 'orden potencia' } as never))).toBe(
    'Orden de modelos: potencia (el router lo relee solo)',
  )
  const p = escrituras[0]
  expect((p?.ruta ?? '').replace(/\\/g, '/')).toBe('C:/temporal/catalogo.json')
  expect(p?.texto.endsWith('}\n')).toBe(true)
  expect(p?.texto.startsWith('{\n  "version": 2,')).toBe(true)
  const guardado = JSON.parse(p?.texto ?? '{}') as typeof inicial
  expect(guardado.config.orden).toBe('potencia')
  // la clave de al lado y el resto del catálogo quedan como estaban
  expect(guardado.config.timeout_s).toBe(300)
  expect(guardado.version).toBe(2)
  expect(guardado.nota).toBe('ojo')
  expect(guardado.niveles).toEqual({ codigo: ['a'] })
  expect(texto(await $.command.run({ command: 'modelos', args: 'orden fiable' } as never))).toBe(
    'Orden de modelos: fiable (el router lo relee solo)',
  )
  expect((JSON.parse(escrituras[1]?.texto ?? '{}') as typeof inicial).config.orden).toBe('fiable')
})

test('/modelos orden estado dice el orden vigente y una línea por modelo de la cadena de código', async ($, on) => {
  const cuerpo = JSON.stringify({
    ...MUESTRA,
    orden: 'potencia',
    cadena: {
      codigo: [
        { id: 'gpt-oss-120b-ollama', nota: 'el mejor escribiendo código', estado: 'listo' },
        { id: 'nemotron-ultra', nota: null, estado: 'enfriado' },
      ],
    },
  })
  on('http.fetch', () => ok(cuerpo))
  expect(texto(await $.command.run({ command: 'modelos', args: 'orden estado' } as never))).toBe(
    'orden: potencia\ngpt-oss-120b-ollama el mejor escribiendo código listo\nnemotron-ultra sin nota enfriado',
  )
})

test('/modelos orden estado sin router lo dice en una línea, y un argumento raro da el uso', async ($, on) => {
  on('http.fetch', () => {
    throw new Error('conexión rechazada')
  })
  const parado = texto(await $.command.run({ command: 'modelos', args: 'orden estado' } as never))
  expect(parado).toContain('El router no responde')
  expect(parado.includes('\n')).toBe(false)
  for (const args of ['orden', 'orden rapido']) {
    expect(texto(await $.command.run({ command: 'modelos', args } as never))).toBe('Uso: /modelos orden potencia|fiable|estado')
  }
})

// ---------------------------------------------------------------------------- freebuff en el panel (código)

const FB_MODELOS = [
  { nombre: 'GLM 5.3 Flash', nota: 32.8, multiplicador: 4 },
  { nombre: 'DeepSeek V4.1 Flash', nota: 26.8, multiplicador: 3 },
  { nombre: 'Nemotron 3.5 Lightning', nota: 0.5, multiplicador: 0 },
  { nombre: 'Glyph Cluster', nota: null, multiplicador: 0 },
]
const CADENA: FilaCadena[] = [
  { id: 'glm53-nvidia', nota: 41.9, estado: 'enfriado' },
  { id: 'beam-ollama', nota: 3.0, estado: 'listo' },
  { id: 'nemotron-ultra-nvidia', nota: 0.5, estado: 'listo' },
]
const panelFb = (extra: Partial<PanelFreebuff> = {}): PanelFreebuff => ({
  modo: 'auto',
  modelo: null,
  horas: 5,
  hora: '23-10 14:20',
  modelos: FB_MODELOS,
  mirando: false,
  ...extra,
})

test('código: router y freebuff en una lista; freebuff entra delante del primero del router con menos nota', () => {
  const f = filasCodigo(CADENA, panelFb(), undefined)
  // empate a 0,5: el router va delante, como decide el mod freebuff (solo gana con MÁS nota)
  expect(f.map(x => x.id)).toEqual([
    'glm53-nvidia',
    'GLM 5.3 Flash',
    'DeepSeek V4.1 Flash',
    'beam-ollama',
    'nemotron-ultra-nvidia',
    'Nemotron 3.5 Lightning',
    'Glyph Cluster',
  ])
  expect(f.find(x => x.id === 'GLM 5.3 Flash')).toMatchObject({ quien: 'freebuff', libre: true, estado: 'pide 4 h · cabe' })
  expect(f.find(x => x.id === 'Glyph Cluster')).toMatchObject({ libre: true, estado: 'no gasta horas' })
  expect(f.find(x => x.id === 'glm53-nvidia')).toMatchObject({ quien: 'router', libre: false, estado: 'enfriado' })
})

test('código: con 3 h GLM 5.3 Flash no cabe; sin horas leídas solo valen los que no gastan', () => {
  expect(filasCodigo(CADENA, panelFb({ horas: 3 }), undefined).find(x => x.id === 'GLM 5.3 Flash')).toMatchObject({
    libre: false,
    estado: 'pide 4 h · no cabe',
  })
  expect(filasCodigo(CADENA, panelFb({ horas: null }), undefined).find(x => x.id === 'DeepSeek V4.1 Flash')).toMatchObject({
    libre: false,
    estado: 'pide 3 h · horas sin leer',
  })
})

test('código: la estrella marca el fijado del router y el modelo fijado de freebuff', () => {
  const f = filasCodigo(CADENA, panelFb({ modo: 'on', modelo: 'DeepSeek V4.1 Flash' }), 'beam-ollama')
  expect(f.filter(x => x.fijado).map(x => x.id)).toEqual(['DeepSeek V4.1 Flash', 'beam-ollama'])
})

test('a quién iría ahora un agente de código: lo mismo que decide el mod freebuff', () => {
  expect(quienVa(CADENA, panelFb())).toBe('freebuff con GLM 5.3 Flash')
  expect(quienVa([{ id: 'glm53-nvidia', nota: 41.9, estado: 'listo' }, ...CADENA.slice(1)], panelFb())).toBe('router con glm53-nvidia')
  expect(quienVa(CADENA, panelFb({ horas: 0 }))).toBe('router con beam-ollama')
  expect(quienVa(CADENA, panelFb({ modo: 'off' }))).toBe('router con beam-ollama')
  expect(quienVa(CADENA, panelFb({ modo: 'on', modelo: 'DeepSeek V4.1 Flash' }))).toBe('freebuff con DeepSeek V4.1 Flash')
  expect(quienVa(CADENA, panelFb({ modo: 'on' }))).toBe('freebuff con el mejor que quepa en sus horas')
  expect(quienVa([], panelFb({ modo: 'off' }))).toBe('ninguno del router libre ahora')
})

/** Los archivos que lee el panel para freebuff y el catálogo, en memoria; cada escritura queda apuntada. */
const archivosFb = (on: Parameters<typeof mock.env>[0], inicial: { modo?: unknown; horas?: unknown } = {}) => {
  const vivos: Record<string, string> = {
    potencia: JSON.stringify({
      modelos: {
        'glm53-nvidia': { notas: { 'codigo-agentes': 41.9 } },
        'fb:glm-5.3-flash': { notas: { 'codigo-agentes': 32.8 }, nombre_freebuff: 'GLM 5.3 Flash', multiplicador: 4 },
        'fb:deepseek-v4.1-flash': { notas: { 'codigo-agentes': 26.8 }, nombre_freebuff: 'DeepSeek V4.1 Flash', multiplicador: 3 },
      },
    }),
    catalogo: JSON.stringify({ config: { orden: 'potencia' }, niveles: {} }),
  }
  if (inicial.modo !== undefined) vivos.modo = JSON.stringify(inicial.modo)
  if (inicial.horas !== undefined) vivos.horas = JSON.stringify(inicial.horas)
  const cual = (ruta: string): string => {
    const r = ruta.replaceAll('\\', '/')
    if (r.endsWith('/listas/potencia.json')) return 'potencia'
    if (r.endsWith('/.freebuff/modo.json')) return 'modo'
    if (r.endsWith('/.freebuff/horas.json')) return 'horas'

    return r.endsWith('/catalogo.json') ? 'catalogo' : '?'
  }
  const escritos: { cual: string; texto: string }[] = []
  on('fs.read', (_$, e) => {
    const v = vivos[cual(e.path)]
    if (v === undefined) throw new Error('no existe')

    return { value: v } as never
  })
  on('fs.write', (_$, e) => {
    const c = cual(e.path)
    vivos[c] = e.text
    escritos.push({ cual: c, texto: e.text })

    return { value: undefined } as never
  })

  return escritos
}
const CON_CADENA = JSON.stringify({ ...MUESTRA, orden: 'potencia', fijados: {}, cadena: { codigo: CADENA } })

test('el panel enseña código con freebuff: su modo, las horas, la lista mezclada y a quién iría ahora', async ($, on) => {
  on('http.fetch', () => ok(CON_CADENA))
  archivosFb(on, { modo: { modo: 'auto', modelo: null }, horas: { horas: 5, leido: 1, hora: '23-10 14:20' } })
  await $.command.run({ command: 'modelos', args: 'estado' } as never)
  const ui = await $.ui.mount(PANE)
  expect(await ui.find({ type: 'Text', text: /CÓDIGO/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /freebuff auto · opencode off/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /→ freebuff con GLM 5\.3 Flash/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /5 h hoy/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /orden potencia/ })).toBeDefined()
  expect(await ui.find({ type: 'Button', key: 'c-freebuff-DeepSeek V4.1 Flash' })).toBeDefined()
  expect(await ui.find({ type: 'Button', key: 'c-router-beam-ollama' })).toBeDefined()
  await ui.unmount()
})

test('pulsar un modelo de freebuff lo fija (siempre freebuff con él); otra vez lo suelta a automático', async ($, on) => {
  on('http.fetch', () => ok(CON_CADENA))
  const escritos = archivosFb(on, { modo: { modo: 'auto', modelo: null } })
  await $.command.run({ command: 'modelos', args: 'estado' } as never)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'c-freebuff-DeepSeek V4.1 Flash' })
  expect(await ui.find({ type: 'Text', text: /→ freebuff con DeepSeek V4\.1 Flash/ })).toBeDefined()
  await ui.press({ key: 'c-freebuff-DeepSeek V4.1 Flash' })
  await ui.unmount()
  expect(escritos.filter(x => x.cual === 'modo').map(x => JSON.parse(x.texto) as unknown)).toEqual([
    { modo: 'on', modelo: 'DeepSeek V4.1 Flash' },
    { modo: 'auto', modelo: null },
  ])
})

test('f cambia freebuff de apagado a automático, a siempre y vuelta a apagado', async ($, on) => {
  on('http.fetch', () => ok(CON_CADENA))
  const escritos = archivosFb(on)
  await $.command.run({ command: 'modelos', args: 'estado' } as never)
  const ui = await $.ui.mount(PANE)
  expect(await ui.find({ type: 'Text', text: /freebuff off · opencode off/ })).toBeDefined()
  await ui.press({ key: 'fb-modo' })
  expect(await ui.find({ type: 'Text', text: /freebuff auto · opencode off/ })).toBeDefined()
  await ui.press({ key: 'fb-modo' })
  await ui.press({ key: 'fb-modo' })
  await ui.unmount()
  expect(escritos.filter(x => x.cual === 'modo').map(x => (JSON.parse(x.texto) as { modo: string }).modo)).toEqual(['auto', 'on', 'off'])
})

test('pulsar un modelo del router en la lista de código lo fija como primero del nivel código', async ($, on) => {
  const llamadas: { url: string; body?: string }[] = []
  on('http.fetch', ($2, e) => {
    llamadas.push({ url: e.url, ...(e.init?.body === undefined ? {} : { body: e.init.body }) })

    return ok(CON_CADENA)
  })
  archivosFb(on)
  await $.command.run({ command: 'modelos', args: 'estado' } as never)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'c-router-beam-ollama' })
  await ui.unmount()
  const fijar = llamadas.find(l => l.url.endsWith('/_libre/fijar'))
  expect(JSON.parse(fijar?.body ?? '{}')).toEqual({ nivel: 'codigo', modelo: 'beam-ollama' })
})

test('h mira las horas con fb.py estado; o cambia el orden de potencia a fiable', async ($, on) => {
  on('http.fetch', () => ok(CON_CADENA))
  const escritos = archivosFb(on)
  const corridas: string[] = []
  on('process.run', (_$, e) => {
    corridas.push(e.argv.join(' '))

    return salida(JSON.stringify({ horas_restantes: 2, trabajos: [] })) as never
  })
  await $.command.run({ command: 'modelos', args: 'estado' } as never)
  const ui = await $.ui.mount(PANE)
  expect(await ui.find({ type: 'Text', text: /horas sin leer/ })).toBeDefined()
  await ui.press({ key: 'fb-horas' })
  expect(await ui.find({ type: 'Text', text: /2 h hoy/ })).toBeDefined()
  await ui.press({ key: 'orden' })
  await ui.unmount()
  expect(corridas.some(c => c.endsWith('fb.py estado'))).toBe(true)
  const cat = escritos.find(x => x.cual === 'catalogo')
  expect((JSON.parse(cat?.texto ?? '{}') as { config?: { orden?: string } }).config?.orden).toBe('fiable')
})

// ---------------------------------------------------------------------------- agente opencode (siempre gratis)

test('opencode sale siempre por libre/rapido con el recordatorio libre: sin free, con free y pida el modelo que pida', CON_CEREBRO, async ($, on) => {
  const { vistos, encargos } = montarFb(on)
  on('http.fetch', () => ok(SALUD) as never)
  await $.agent.spawn(arranque('opencode', undefined, 'Arreglar el bug'))
  await $.agent.spawn(arranque('opencode', 'claude-sonnet-5-5', 'Arreglar el bug'))
  await $.command.run({ command: 'modelos', args: 'free on' } as never)
  await $.agent.spawn(arranque('opencode', 'fable', 'Decidir la ruta'))
  await $.agent.spawn(arranque('opencode', 'claude-opus-5-5', 'Decidir la ruta'))
  expect(vistos).toEqual(['libre/rapido', 'libre/rapido', 'libre/rapido', 'libre/rapido'])
  expect(encargos[0]).toContain(RECORDATORIO_LIBRE)
})

test('opencode sin router se rechaza con un mensaje propio (necesita el router para su lector) y nunca se lanza por Claude', CON_CEREBRO, async ($, on) => {
  const { vistos, vars } = montarFb(on, {})
  let vivo = true
  on('http.fetch', () => {
    if (!vivo) throw new Error('conexión rechazada')

    return ok(SALUD) as never
  })
  const r1 = await $.agent.spawn(arranque('opencode', 'claude-sonnet-5-5', 'Arreglar el bug'))
  expect(r1.deny).toBe(SIN_ROUTER_OPENCODE)
  expect(r1.deny).toContain('opencode necesita el router')
  expect(r1.deny).toContain('lector')
  expect(r1.deny).not.toContain('freebuff')
  vars.ANTHROPIC_BASE_URL = 'https://pasarela.empresa.example'
  expect((await $.agent.spawn(arranque('opencode', undefined, 'Arreglar el bug'))).deny).toBe(SIN_ROUTER_OPENCODE)
  vars.ANTHROPIC_BASE_URL = URL_ROUTER
  vivo = false
  expect((await $.agent.spawn(arranque('opencode', 'fable', 'Arreglar el bug'))).deny).toBe(SIN_ROUTER_OPENCODE)
  expect(vistos).toEqual([])
})

test('opencode en un paso sin base URL o sin modelo libre no cae a Claude: contesta con su error; freebuff conserva el suyo', CON_CEREBRO, async ($, on) => {
  const { vars } = montarFb(on)
  on('http.fetch', () => ok(SALUD) as never)
  const pasos: string[] = []
  on('turn.step', pasoFalso(pasos) as never)
  const oc = await $.agent.spawn(arranque('opencode', undefined, 'Arreglar el bug'))
  const fb = await $.agent.spawn(arranque('freebuff', undefined, 'Buscar algo'))
  expect(oc.agentId).toBe('fb-1')
  expect(fb.agentId).toBe('fb-2')
  delete vars.ANTHROPIC_BASE_URL
  const trozos: unknown[] = []
  for await (const c of $.turn.step({ turnId: 't1', index: 0, model: 'libre/rapido', messageCount: 2, agentId: 'fb-1' })) trozos.push(c)
  // el motor repite el paso con Claude tras un 429 del router: tampoco sale
  const trozos2: unknown[] = []
  for await (const c of $.turn.step({ turnId: 't2', index: 0, model: 'claude-sonnet-5-5', messageCount: 2, agentId: 'fb-1' })) trozos2.push(c)
  const trozos3: unknown[] = []
  for await (const c of $.turn.step({ turnId: 't3', index: 0, model: 'libre/rapido', messageCount: 2, agentId: 'fb-2' })) trozos3.push(c)
  expect(pasos).toEqual([])
  expect(JSON.stringify(trozos)).toContain('opencode necesita el router')
  expect(JSON.stringify(trozos2)).toContain('opencode: el router no tiene modelo gratis rápido')
  expect(JSON.stringify(trozos3)).toContain('freebuff necesita el router')
})

/** Un mod «opencode» de mentira que, como el de verdad con /opencode on, pasa el constructor al agente opencode en libre/rapido. */
const opencodeFalso = {
  name: 'opencode-falso',
  tier: 'append' as const,
  register: (on: Parameters<Register>[0]) => {
    on('agent.spawn', async ($, e, next) => (e.subagentType === 'constructor' ? next({ ...e, subagentType: 'opencode', model: 'libre/rapido' }) : next(e)))
  },
}

test('opencode reescrito por otro mod (lo dice $.agent.list) tampoco cae a Sonnet', { plugins: [cerebroFalso, opencodeFalso] }, async ($, on) => {
  const lanzados: { id: string; type: string }[] = []
  on('agent.spawn', (_$, e) => {
    const id = `oc-${lanzados.length + 1}`
    lanzados.push({ id, type: e.subagentType })

    return { model: e.model ?? 'x', agentId: id }
  })
  on('agent.list', () => ({ value: lanzados.map(a => ({ id: a.id, type: a.type, description: 'x', status: 'running' })) }) as never)
  const vars = entorno(on, { ANTHROPIC_BASE_URL: URL_ROUTER })
  almacen(on)
  mock.clock(on)
  on('http.fetch', () => ok(SALUD) as never)
  const pasos: string[] = []
  on('turn.step', pasoFalso(pasos) as never)
  const r = await $.agent.spawn(arranque('constructor', 'claude-sonnet-5-5', 'Arreglar el bug'))
  expect(lanzados[0]).toEqual({ id: r.agentId, type: 'opencode' })
  delete vars.ANTHROPIC_BASE_URL
  const trozos: unknown[] = []
  for await (const c of $.turn.step({ turnId: 't1', index: 0, model: 'libre/rapido', messageCount: 2, agentId: r.agentId })) trozos.push(c)
  expect(pasos).toEqual([])
  expect(JSON.stringify(trozos)).toContain('opencode necesita el router')
})

// ---------------------------------------------------------------------------- opencode en el panel (código)

const OC_MODELOS = [
  { nombre: 'opencode/glm-5.3-flash-free', nota: 32.8, estado: 'listo · probado 10:05', libre: true },
  { nombre: 'opencode/beam-free', nota: 3.0, estado: 'cuota · 09:40', libre: false },
  { nombre: 'openrouter/nvidia/nemotron-3-ultra-550b-a55b:free', nota: 0.5, estado: 'listo · probado 10:06', libre: true },
  { nombre: 'opencode/big-pickle', nota: null, estado: 'sin probar', libre: true },
]
const panelOc = (extra: Partial<PanelOpencode> = {}): PanelOpencode => ({ modo: 'auto', modelo: null, modelos: OC_MODELOS, ...extra })

test('estadoOpencode: listo si respondió, el motivo si falló hace menos de 3 h, sin probar si no hay dato o el fallo caducó', () => {
  const ahora = Date.parse('2026-10-25T12:00:00Z')
  expect(estadoOpencode({ ok: true, motivo: 'ok', hora: '2026-10-25 10:05:33', ts: ahora - 1000 }, ahora)).toEqual({ estado: 'listo · probado 10:05', libre: true })
  expect(estadoOpencode({ ok: false, motivo: 'cuota', hora: '2026-10-25 11:40:00', ts: ahora - 20 * 60_000 }, ahora)).toEqual({ estado: 'cuota · 11:40', libre: false })
  expect(estadoOpencode({ ok: false, motivo: 'cuota', hora: '2026-10-25 08:00:00', ts: ahora - 4 * 3_600_000 }, ahora)).toEqual({ estado: 'sin probar', libre: true })
  expect(estadoOpencode(undefined, ahora)).toEqual({ estado: 'sin probar', libre: true })
  // cobró: no caduca nunca y no está libre (igual que mod/opencode)
  expect(estadoOpencode({ ok: false, motivo: 'cobra', hora: '2026-10-25 08:00:00', ts: ahora - 4 * 3_600_000 }, ahora)).toEqual({ estado: 'cobra · 08:00', libre: false })
  expect(estadoOpencode('roto', ahora)).toEqual({ estado: 'sin probar', libre: true })
})

test('código con tres fuentes: por nota; a igual nota, router, freebuff y opencode', () => {
  const f = filasCodigo(CADENA, panelFb(), undefined, panelOc())
  expect(f.map(x => `${x.quien}:${x.id}`)).toEqual([
    'router:glm53-nvidia',
    'freebuff:GLM 5.3 Flash',
    'opencode:opencode/glm-5.3-flash-free',
    'freebuff:DeepSeek V4.1 Flash',
    'router:beam-ollama',
    'opencode:opencode/beam-free',
    'router:nemotron-ultra-nvidia',
    'freebuff:Nemotron 3.5 Lightning',
    'opencode:openrouter/nvidia/nemotron-3-ultra-550b-a55b:free',
    'freebuff:Glyph Cluster',
    'opencode:opencode/big-pickle',
  ])
  expect(f.find(x => x.id === 'opencode/beam-free')).toMatchObject({ quien: 'opencode', libre: false, estado: 'cuota · 09:40', nota: 3 })
  // sin opencode la lista es la de antes
  expect(filasCodigo(CADENA, panelFb(), undefined).map(x => x.id)).toEqual(filasCodigo(CADENA, panelFb(), undefined, null).map(x => x.id))
  expect(filasCodigo(CADENA, panelFb(), undefined, panelOc({ modelos: [] })).some(x => x.quien === 'opencode')).toBe(false)
  // solo opencode y router: el mejor de opencode con 32,8 entra tras glm53 (41,9)
  expect(filasCodigo(CADENA, null, undefined, panelOc()).slice(0, 3).map(x => x.id)).toEqual(['glm53-nvidia', 'opencode/glm-5.3-flash-free', 'beam-ollama'])
})

test('código: la estrella marca el modelo fijado de opencode solo con el modo siempre', () => {
  expect(filasCodigo(CADENA, null, undefined, panelOc({ modo: 'on', modelo: 'opencode/beam-free' })).filter(x => x.fijado).map(x => x.id)).toEqual(['opencode/beam-free'])
  expect(filasCodigo(CADENA, null, undefined, panelOc({ modo: 'auto', modelo: 'opencode/beam-free' })).some(x => x.fijado)).toBe(false)
})

test('a quién iría ahora con opencode: apagado, auto con empate, siempre y modelo fijado', () => {
  const oc = panelOc({ modo: 'auto' })
  // freebuff apagado, opencode auto: gana el mejor opencode libre si supera al primero listo del router (3,0)
  expect(quienVa(CADENA, panelFb({ modo: 'off' }), oc)).toBe('opencode con opencode/glm-5.3-flash-free')
  // freebuff y opencode empatan a 32,8: freebuff
  expect(quienVa(CADENA, panelFb(), oc)).toBe('freebuff con GLM 5.3 Flash')
  // freebuff sin horas: el mejor libre es opencode
  expect(quienVa(CADENA, panelFb({ horas: 0 }), oc)).toBe('opencode con opencode/glm-5.3-flash-free')
  // el mejor de opencode no está libre: se salta
  const caido = panelOc({ modelos: OC_MODELOS.map(m => (m.nombre.includes('glm') ? { ...m, libre: false, estado: 'cuota · 09:00' } : m)) })
  expect(quienVa(CADENA, null, caido)).toBe('router con beam-ollama')
  // cobró hace más de 3 h: sigue fuera
  const cobro = panelOc({ modelos: OC_MODELOS.map(m => (m.nombre.includes('glm') ? { ...m, libre: false, estado: 'cobra · 08:00' } : m)) })
  expect(quienVa(CADENA, null, cobro)).toBe('router con beam-ollama')
  expect(quienVa(CADENA, null, panelOc({ modo: 'off' }))).toBe('router con beam-ollama')
  expect(quienVa(CADENA, null, panelOc({ modo: 'on', modelo: 'opencode/beam-free' }))).toBe('opencode con opencode/beam-free')
  expect(quienVa(CADENA, null, panelOc({ modo: 'on' }))).toBe('opencode con el mejor que esté disponible')
  // con los dos en «siempre» gana freebuff, como antes
  expect(quienVa(CADENA, panelFb({ modo: 'on' }), panelOc({ modo: 'on' }))).toBe('freebuff con el mejor que quepa en sus horas')
  // sin opencode, igual que siempre
  expect(quienVa(CADENA, panelFb())).toBe('freebuff con GLM 5.3 Flash')
})

/** Los archivos de opencode y la tabla de potencia en memoria; cada escritura de modo.json queda apuntada. */
const archivosOc = (on: Parameters<typeof mock.env>[0], inicial: { modo?: unknown; disponibles?: unknown; sinCarpeta?: boolean } = {}) => {
  const vivos: Record<string, string> = {
    potencia: JSON.stringify({
      modelos: {
        'glm53-nvidia': { notas: { 'codigo-agentes': 41.9 } },
        'fb:glm-5.3-flash': { notas: { 'codigo-agentes': 32.8 }, nombre_freebuff: 'GLM 5.3 Flash', multiplicador: 4 },
        'oc:glm-5.3-flash-free': { proveedor: 'opencode', notas: { 'codigo-agentes': 32.8 }, nombre_opencode: 'opencode/glm-5.3-flash-free' },
        'oc:beam-free': { proveedor: 'opencode', notas: { 'codigo-agentes': 3 }, nombre_opencode: 'opencode/beam-free' },
        'oc:big-pickle': { proveedor: 'opencode', notas: { 'codigo-agentes': null }, nombre_opencode: 'opencode/big-pickle' },
      },
    }),
  }
  if (inicial.modo !== undefined) vivos.modo = JSON.stringify(inicial.modo)
  if (inicial.disponibles !== undefined) vivos.disponibles = JSON.stringify(inicial.disponibles)
  const cual = (ruta: string): string => {
    const r = ruta.replaceAll('\\', '/')
    if (r.endsWith('/listas/potencia.json')) return 'potencia'
    if (r.endsWith('/.opencode-mod/modo.json')) return 'modo'
    if (r.endsWith('/.opencode-mod/disponibles.json')) return 'disponibles'

    return '?'
  }
  let carpeta = inicial.sinCarpeta !== true
  const escritos: { cual: string; texto: string }[] = []
  on('fs.read', (_$, e) => {
    const v = vivos[cual(e.path)]
    if (v === undefined) throw new Error('no existe')

    return { value: v } as never
  })
  on('fs.write', (_$, e) => {
    const c = cual(e.path)
    if (c === 'modo' && !carpeta) throw new Error('ENOENT')
    vivos[c] = e.text
    escritos.push({ cual: c, texto: e.text })

    return { value: undefined } as never
  })
  on('process.run', (_$, e) => {
    if (e.argv.join(' ').includes('makedirs')) carpeta = true

    return salida('') as never
  })

  return escritos
}
const AHORA_MS = Date.now()
const DISPONIBLES = {
  'opencode/glm-5.3-flash-free': { ok: true, motivo: 'ok', hora: '2026-10-25 10:05:33', ts: AHORA_MS - 60_000, segundos: 4 },
  'opencode/beam-free': { ok: false, motivo: 'cuota', hora: '2026-10-25 09:40:00', ts: AHORA_MS - 60_000, segundos: 90 },
}

test('el panel enseña la caja de código con las tres fuentes: título, modo de opencode, estados y la tecla k', async ($, on) => {
  on('http.fetch', () => ok(CON_CADENA))
  archivosOc(on, { modo: { modo: 'auto', modelo: null }, disponibles: DISPONIBLES })
  await $.command.run({ command: 'modelos', args: 'estado' } as never)
  const ui = await $.ui.mount(PANE)
  expect(await ui.find({ type: 'Text', text: /CÓDIGO/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /opencode auto/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /→ / })).toBeDefined()
  expect(await ui.find({ type: 'Button', key: 'c-opencode-opencode/glm-5.3-flash-free' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /listo · probado 10:05/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /cuota · 09:40/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /sin probar/ })).toBeDefined()
  expect(await ui.find({ type: 'Button', key: 'oc-modo' })).toBeDefined()
  await ui.unmount()
})

test('k cambia opencode de apagado a automático, a siempre y vuelta a apagado, escribiendo modo.json', async ($, on) => {
  on('http.fetch', () => ok(CON_CADENA))
  const escritos = archivosOc(on)
  await $.command.run({ command: 'modelos', args: 'estado' } as never)
  const ui = await $.ui.mount(PANE)
  expect(await ui.find({ type: 'Text', text: /opencode off/ })).toBeDefined()
  await ui.press({ key: 'oc-modo' })
  await ui.press({ key: 'oc-modo' })
  expect(await ui.find({ type: 'Text', text: /opencode siempre/ })).toBeDefined()
  await ui.press({ key: 'oc-modo' })
  await ui.unmount()
  expect(escritos.filter(x => x.cual === 'modo').map(x => JSON.parse(x.texto) as unknown)).toEqual([
    { modo: 'auto', modelo: null },
    { modo: 'on', modelo: null },
    { modo: 'off', modelo: null },
  ])
})

test('pulsar una fila de opencode escribe {modo: on, modelo}; otra vez la suelta a automático', async ($, on) => {
  on('http.fetch', () => ok(CON_CADENA))
  const escritos = archivosOc(on, { modo: { modo: 'auto', modelo: null }, disponibles: DISPONIBLES })
  await $.command.run({ command: 'modelos', args: 'estado' } as never)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'c-opencode-opencode/beam-free' })
  expect(await ui.find({ type: 'Text', text: /→ opencode con opencode\/beam-free/ })).toBeDefined()
  await ui.press({ key: 'c-opencode-opencode/beam-free' })
  await ui.unmount()
  expect(escritos.filter(x => x.cual === 'modo').map(x => JSON.parse(x.texto) as unknown)).toEqual([
    { modo: 'on', modelo: 'opencode/beam-free' },
    { modo: 'auto', modelo: null },
  ])
})

test('si ~/.opencode-mod aún no existe, el panel crea la carpeta y guarda el modo', async ($, on) => {
  on('http.fetch', () => ok(CON_CADENA))
  const escritos = archivosOc(on, { sinCarpeta: true })
  await $.command.run({ command: 'modelos', args: 'estado' } as never)
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'oc-modo' })
  await ui.unmount()
  expect(escritos.filter(x => x.cual === 'modo').map(x => JSON.parse(x.texto) as unknown)).toEqual([{ modo: 'auto', modelo: null }])
})

// ---------------------------------------------------------------------------- el panel rediseñado

const PANE_EN = (columnas: number) =>
  ({ plugin: 'modelos', surface: 'terminal', component: 'Pane', requestId: 'modelos', props: { title: 'Modelos', isFocused: true, bodyColumns: columnas, placement: 'dock' } as never }) as const

const ESTADO_PANEL = {
  modo: 'libre',
  auto_libre: true,
  fijados: {},
  nota: 'OpenRouter casi sin cupo: los niveles siguen por NVIDIA',
  pid: 1,
  alias_claude: {},
  version: '0.2.0',
  orden: 'fiable',
  niveles: {
    dificil: [
      fila('glm-5.3', { proveedor: 'nvidia', fijado: true, ok: 12, err: 0 }),
      fila('nemotron-ultra-nvidia', { proveedor: 'nvidia', ctx: 1048576, ok: 3, err: 1, enfriado: true, motivo: '429 Provider returned error', reintento_en: 240 }),
      fila('kimi-k3', { proveedor: 'openrouter', clave: false }),
    ],
    medio: [fila('gemini35-flash-lite', { proveedor: 'google', ctx: 1048576, ok: 40, err: 2 })],
    rapido: [fila('sin-clave', { clave: false })],
  },
  cuotas: { openrouter: { gratis_dia: { used: 13, limit: 50, remaining: 37 }, es_gratuita: true } },
  cadena: {
    codigo: [
      { id: 'glm53-nvidia', nota: 41.9, estado: 'listo' },
      { id: 'nemotron-ultra-nvidia', nota: 0.5, estado: 'enfriado' },
    ],
  },
}
const POTENCIA_PANEL = {
  modelos: {
    'fb:glm-5.3-flash': { notas: { 'codigo-agentes': 32.8 }, nombre_freebuff: 'GLM 5.3 Flash', multiplicador: 0 },
    'fb:deepseek-v4.1-flash': { notas: { 'codigo-agentes': 26.8 }, nombre_freebuff: 'DeepSeek V4.1 Flash', multiplicador: 4 },
    'oc:glm-5.3-flash-free': { proveedor: 'opencode', notas: { 'codigo-agentes': 32.8 }, nombre_opencode: 'opencode/glm-5.3-flash-free' },
    'oc:beam-free': { proveedor: 'opencode', notas: { 'codigo-agentes': 3 }, nombre_opencode: 'opencode/beam-free' },
  },
}
const CATEGORIAS_PANEL = {
  categorias: [
    {
      id: 'codigo-agentes',
      titulo: 'Programar como agente: arreglar código real, usar la terminal y las herramientas',
      para_que_sirve: 'Qué modelo arregla código real de principio a fin con herramientas, sin que le lleves de la mano.',
      metrica: 'Terminal-Bench 4.0 medido por Artificial Analysis (66 tareas de terminal)',
      fuente_url: 'https://artificialanalysis.ai/leaderboards/models',
      fecha_dato: '2026-10-18',
      independiente: true,
      filas: [
        { puesto: 1, modelo: 'GPT-6 Astra', puntuacion: '59,6 %', gratis_ahora: [], en_catalogo: null },
        { puesto: 2, modelo: 'Beam 1.0', puntuacion: '3,0 %', gratis_ahora: [{ via: 'ollama-cloud', id: 'beam' }], en_catalogo: null },
        { puesto: 3, modelo: 'Nemotron 3 Ultra 550B', puntuacion: '0,5 %', gratis_ahora: [{ via: 'openrouter', id: 'n' }, { via: 'ollama-cloud', id: 'n' }], en_catalogo: null },
      ],
    },
    {
      id: 'razonamiento',
      titulo: 'Razonar y ciencia difícil',
      para_que_sirve: 'Problemas difíciles de ciencia.',
      metrica: 'HLE',
      fuente_url: 'https://a.b/c',
      fecha_dato: '2026-10-18',
      independiente: false,
      filas: [],
    },
  ],
}

/**
 * El panel con todo lo que enseña, sin tocar el router de verdad: estado del router, listas, modos de freebuff y opencode.
 * Sin `aqui: false` la sesión va por el router (queda «router»); con él es directa. `horas` hace de `fb.py estado`.
 * Devuelve el reloj de mentira, las órdenes de fijar que llegaron al router y cuántas veces pidió el mod redibujar el panel.
 */
const montarPanel = async (
  $: Engine,
  on: Parameters<typeof mock.env>[0],
  opciones: { estado?: unknown; aqui?: boolean; horas?: () => Promise<unknown>; abiertos?: unknown[]; abrir?: boolean } = {},
) => {
  const reloj = mock.clock(on, { now: 10_000_000 })
  const fijados: unknown[] = []
  let dibujos = 0
  // cada vez que el mod pide redibujar (el latido) se cuenta aquí
  on('ui.invalidate', async (_$, e, next) => {
    dibujos++

    return next(e)
  })
  entorno(on)
  almacen(on)
  on('http.fetch', (_$, e) => {
    if (e.url.endsWith('/_libre/fijar')) fijados.push(JSON.parse(String(e.init?.body ?? '{}')))

    return (e.url.endsWith('/_libre/salud') ? ok(SALUD) : ok(JSON.stringify(opciones.estado ?? ESTADO_PANEL))) as never
  })
  on('fs.read', (_$, e) => {
    const r = e.path.replaceAll('\\', '/')
    if (r.endsWith('/listas/potencia.json')) return { value: JSON.stringify(POTENCIA_PANEL) } as never
    if (r.endsWith('/listas/categorias.json')) return { value: JSON.stringify(CATEGORIAS_PANEL) } as never
    if (r.endsWith('/.freebuff/modo.json')) return { value: JSON.stringify({ modo: 'auto', modelo: null }) } as never
    if (r.endsWith('/.freebuff/horas.json')) return { value: JSON.stringify({ horas: 3, leido: 1, hora: '10-11 08:00' }) } as never
    if (r.endsWith('/.opencode-mod/modo.json')) return { value: JSON.stringify({ modo: 'auto', modelo: null }) } as never
    throw new Error('no existe')
  })
  on('fs.write', () => ({ value: undefined }) as never)
  on('ui.open', (_$, e) => {
    opciones.abiertos?.push(e)

    return { value: { isPlaced: true } } as never
  })
  on('ui.status', () => ({ value: undefined }) as never)
  on('process.run', async () => (opciones.horas === undefined ? salida('{}') : await opciones.horas()) as never)
  if (opciones.aqui !== false) await $.command.run({ command: 'modelos', args: 'aqui' } as never)
  if (opciones.abrir !== false) await $.command.run({ command: 'modelos', args: '' } as never)

  return { reloj, fijados, dibujos: () => dibujos }
}

/** Las columnas que ocupa un nodo del panel: en fila suma sus hijos y en columna toma el más ancho; cuenta borde, relleno y la tecla de un botón. */
const columnasDe = (n: unknown): number => {
  if (typeof n === 'string') return [...n].length
  const x = n as Nodo
  const p = x.props ?? {}
  if (x.type === 'Text') return p.wrap === 'wrap' ? 0 : [...textoDe(x)].length
  if (x.type === 'Button') return [...((x.children?.length ?? 0) > 0 ? textoDe(x) : String(p.label ?? ''))].length + (p.hotkey ? 3 : 0)
  const medidas = (x.children ?? []).filter(h => typeof h === 'string' || (typeof h === 'object' && h !== null)).map(columnasDe)
  const hueco = Number(p.columnGap ?? p.gap ?? 0)
  const dentro = p.flexDirection === 'column' ? Math.max(0, ...medidas) : medidas.reduce((a, b) => a + b, 0) + hueco * Math.max(0, medidas.length - 1)
  const total = dentro + (p.borderStyle ? 2 : 0) + Number(p.paddingX ?? 0) * 2

  return typeof p.width === 'number' && total <= p.width ? p.width : total
}

test('el panel cabe en cualquier ancho: ninguna fila pasa de bodyColumns, en niveles y en listas', async ($, on) => {
  await montarPanel($, on)
  for (const columnas of [48, 70, 110]) {
    const ui = await $.ui.mount(PANE_EN(columnas))
    expect(columnasDe(await ui.drawn())).toBeLessThanOrEqual(columnas - 1)
    await ui.press({ key: 'vista' })
    expect(textoDe(await ui.drawn())).toContain('LISTAS')
    expect(columnasDe(await ui.drawn())).toBeLessThanOrEqual(columnas - 1)
    await ui.press({ key: 'vista' })
    expect(textoDe(await ui.drawn())).toContain('NIVELES')
    await ui.unmount()
  }
})

test('el reparto de columnas de la ficha: el contexto se va primero y el alias y el estado siempre caben', () => {
  const datos = { aliasMax: 21, provW: 10, ctxW: 4, errW: 6, estNecesita: 23 }
  const ancho = columnasFicha(110, datos)
  expect(ancho).toMatchObject({ conCtx: true, conErr: true, provW: 10 })
  expect(ancho.aliasW).toBe(21)
  const medio = columnasFicha(65, datos)
  expect(medio).toMatchObject({ conCtx: false, conErr: true, provW: 10 })
  const estrecho = columnasFicha(43, datos)
  expect(estrecho).toMatchObject({ conCtx: false, conErr: false, provW: 6 })
  for (const interior of [43, 65, 110]) {
    const c = columnasFicha(interior, datos)
    expect(5 + c.aliasW + 1 + c.provW + (c.conCtx ? 1 + c.ctxW : 0) + (c.conErr ? 1 + c.errW : 0) + 1 + c.estW).toBe(interior)
  }
})

test('línea de arriba: palabra de la sesión en su color y a la derecha el modo del router y la cuota', async ($, on) => {
  await montarPanel($, on)
  const ui = await $.ui.mount(PANE_EN(70))
  const t = textosDe(await ui.drawn())
  expect(t.find(x => textoDe(x) === '● GRATIS')?.props).toMatchObject({ bold: true, color: 'success' })
  expect(t.some(x => textoDe(x) === '  por el router')).toBe(true)
  expect(t.find(x => textoDe(x) === 'OR 37/50')?.props).toMatchObject({ dimColor: true })
  expect(t.some(x => textoDe(x).startsWith('router libre'))).toBe(true)
  await ui.unmount()
})

test('en modo Anthropic la palabra es ANTHROPIC en suggestion; con la cuota baja, OR sale en error', async ($, on) => {
  const baja = { ...ESTADO_PANEL, modo: 'anthropic', cuotas: { openrouter: { gratis_dia: { used: 45, limit: 50, remaining: 5 }, es_gratuita: true } } }
  await montarPanel($, on, { estado: baja })
  const ui = await $.ui.mount(PANE_EN(70))
  const t = textosDe(await ui.drawn())
  expect(t.find(x => textoDe(x) === '● ANTHROPIC')?.props).toMatchObject({ bold: true, color: 'suggestion' })
  expect(t.find(x => textoDe(x) === 'OR 5/50')?.props).toMatchObject({ color: 'error' })
  expect(t.some(x => textoDe(x).startsWith('router Anthropic'))).toBe(true)
  expect(textoDe(await ui.drawn())).toContain('Anthropic ✓')
  await ui.unmount()
})

test('una sesión directa se llama CLAUDE y dice «tu cuenta»', async ($, on) => {
  await montarPanel($, on, { aqui: false })
  const ui = await $.ui.mount(PANE_EN(70))
  const t = textosDe(await ui.drawn())
  expect(t.find(x => textoDe(x) === '● CLAUDE')?.props).toMatchObject({ bold: true, color: 'suggestion' })
  expect(t.some(x => textoDe(x) === '  tu cuenta')).toBe(true)
  await ui.unmount()
})

test('al arrancar la sesión el panel se abre solo, sin foco: el motor lo acopla a la derecha', async ($, on) => {
  const abiertos: unknown[] = []
  on('ui.open', (_$, e) => {
    abiertos.push(e)

    return { value: { isPlaced: true } } as never
  })
  // sesión por el router (no directa), sin panel abierto y con el arranque del mod aislado
  mock.env(on, { ANTHROPIC_BASE_URL: URL_ROUTER })
  mock.clock(on)
  on('http.fetch', (_$, e) => (e.url.endsWith('/_libre/estado') ? ok(JSON.stringify(ESTADO_PANEL)) : ok(SALUD)) as never)
  on('ui.panes', () => ({ value: [] }) as never)
  on('process.run', async () => salida(`${URL_ROUTER}|`) as never)
  on('state.get', () => ({ value: { value: undefined } }) as never)
  on('command.register', () => ({ value: undefined }) as never)
  on('store.get', () => ({ value: undefined }) as never)
  on('store.set', () => ({ value: undefined }) as never)
  on('session.start', () => ({ cwd: '__HOME__' }) as never)
  await $.session.start({ cwd: '__HOME__', surface: null })
  for (let i = 0; i < 40 && abiertos.length === 0; i++) await new Promise(r => setTimeout(r, 25))
  await new Promise(r => setTimeout(r, 100))
  expect(abiertos).toHaveLength(1)
  expect((abiertos[0] as { pane?: { focus?: boolean } }).pane?.focus).not.toBe(true)
})

test('en línea el panel es una fila, salvo que /modelos lo haya pedido: entonces se dibuja entero', async ($, on) => {
  await montarPanel($, on, { abrir: false })
  const enLinea = { plugin: 'modelos', surface: 'terminal', component: 'Pane', requestId: 'modelos', props: { title: 'Modelos', isFocused: true, bodyColumns: 70, placement: 'inline' } } as never
  const solo = await $.ui.mount(enLinea)
  expect(textoDe(await solo.drawn())).toContain('abre el panel completo')
  await solo.unmount()
  await $.command.run({ command: 'modelos', args: '' } as never)
  const entero = await $.ui.mount(enLinea)
  expect(textoDe(await entero.drawn())).not.toContain('abre el panel completo')
  expect(textoDe(await entero.drawn())).toContain('NIVELES')
  await entero.unmount()
})

test('niveles: ▸ en el elegido, ✗ ninguno listo en error; la ficha lleva ● listo, ◌ en pausa y ✗ sin clave y ninguna frase de ayuda', async ($, on) => {
  await montarPanel($, on)
  const ui = await $.ui.mount(PANE_EN(70))
  const t = textosDe(await ui.drawn())
  expect(t.find(x => textoDe(x).startsWith('glm-5.3 ') && x.props?.color === 'success')).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /✗ ninguno listo/ })).toBeDefined()
  expect(t.find(x => textoDe(x).includes('✗ ninguno listo'))?.props).toMatchObject({ color: 'error' })
  expect(t.find(x => textoDe(x).includes('● listo'))?.props).toMatchObject({ color: 'success' })
  expect(t.find(x => textoDe(x).includes('◌ 4 min · límite de uso'))?.props).toMatchObject({ color: 'warning' })
  expect(t.find(x => textoDe(x).includes('✗ sin clave'))?.props).toMatchObject({ color: 'error' })
  expect(textoDe(await ui.drawn())).toContain('★ glm-5.3')
  expect(textoDe(await ui.drawn())).not.toMatch(/Si uno falla|Pulsa uno|Esc vuelve|Si no cabe|Orden potencia:|bien\/mal/)
  await ui.unmount()
})

test('pulsar una fila de la ficha del nivel fija ese modelo, y el ya fijado se suelta', async ($, on) => {
  const { fijados } = await montarPanel($, on)
  const ui = await $.ui.mount(PANE_EN(70))
  await ui.press({ key: 'm-nemotron-ultra-nvidia' })
  await ui.press({ key: 'm-glm-5.3' })
  await ui.unmount()
  expect(fijados).toEqual([
    { nivel: 'dificil', modelo: 'nemotron-ultra-nvidia' },
    { nivel: 'dificil', modelo: null },
  ])
})

test('código: «CÓDIGO  → destino» con el destino en success, una línea tenue de modos y horas, y todos los botones con su tecla', async ($, on) => {
  await montarPanel($, on)
  const ui = await $.ui.mount(PANE_EN(70))
  const t = textosDe(await ui.drawn())
  expect(t.find(x => textoDe(x) === 'CÓDIGO')?.props).toMatchObject({ bold: true, dimColor: true })
  expect(t.find(x => textoDe(x).startsWith('→ '))?.props).toMatchObject({ color: 'success' })
  expect(t.find(x => textoDe(x) === 'freebuff auto · opencode auto · ')?.props).toMatchObject({ dimColor: true })
  expect(t.some(x => textoDe(x) === '3 h hoy')).toBe(true)
  expect(t.some(x => textoDe(x) === ' · orden fiable')).toBe(true)
  const botones = nodosDe(await ui.drawn()).filter(x => x.type === 'Button')
  for (const [clave, hotkey] of [
    ['modo-libre', 'l'], ['modo-anthropic', 'a'], ['auto', 'p'], ['nivel-dificil', '1'], ['nivel-medio', '2'], ['nivel-rapido', '3'],
    ['fb-modo', 'f'], ['oc-modo', 'k'], ['fb-horas', 'h'], ['orden', 'o'], ['vista', 'v'], ['actualizar', 'r'], ['web', 'w'],
  ] as const) {
    expect(botones.some(b => b.props?.hotkey === hotkey), `${clave} (${hotkey})`).toBe(true)
    expect(await ui.find({ type: 'Button', key: clave })).toBeDefined()
  }
  expect(textoDe(await ui.drawn())).not.toMatch(/Pulsa uno|Orden potencia:|nota estado/)
  await ui.unmount()
})

test('listas: LISTAS con una tecla por categoría, la ficha con título, filas «gratis: …» o de pago, y la medida con su fuente', async ($, on) => {
  await montarPanel($, on)
  const ui = await $.ui.mount(PANE_EN(70))
  await ui.press({ key: 'vista' })
  const todo = textoDe(await ui.drawn())
  expect(todo).toContain('LISTAS')
  expect(todo).toContain('▸ Programar como agente')
  expect(todo).toContain('GPT-6 Astra')
  expect(todo).toContain('de pago')
  expect(todo).toContain('gratis: OpenRouter, Ollama')
  expect(todo).toMatch(/independiente · artificialanalysis\.ai/)
  expect(todo).not.toMatch(/Medida:|Fuente:|Listas por categoría/)
  await ui.press({ key: 'cat-razonamiento' })
  expect(textoDe(await ui.drawn())).toContain('▸ Razonar y ciencia difícil')
  expect(textoDe(await ui.drawn())).toContain('Problemas difíciles de ciencia.')
  expect(await ui.find({ type: 'Button', key: 'cat-codigo-agentes' })).toBeDefined()
  await ui.unmount()
})

test('router parado: «Router parado» en warning, el motivo y los dos botones de siempre', async ($, on) => {
  on('http.fetch', () => {
    throw new Error('conexión rechazada')
  })
  await $.command.run({ command: 'modelos', args: 'estado' } as never)
  const ui = await $.ui.mount(PANE_EN(70))
  expect(textosDe(await ui.drawn()).find(x => textoDe(x) === 'Router parado')?.props).toMatchObject({ bold: true, color: 'warning' })
  expect(textoDe(await ui.drawn())).toContain('El router no responde')
  expect(await ui.find({ type: 'Button', key: 'arrancar' })).toBeDefined()
  expect(await ui.find({ type: 'Button', key: 'actualizar' })).toBeDefined()
  await ui.unmount()
})

test('lineaMedida compacta: la cola (independiente, fuente) se ve siempre y solo se recorta la prueba; sin ancho sale como antes', () => {
  const c = { metrica: 'Terminal-Bench 4.0 medido por Artificial Analysis (66 tareas de terminal)', fecha_dato: '2026-10-18', independiente: true, fuente_url: 'https://artificialanalysis.ai/leaderboards/models' }
  const apretada = lineaMedida(c, 65)
  expect(apretada.length).toBeLessThanOrEqual(65)
  expect(apretada.endsWith(' · independiente · artificialanalysis.ai')).toBe(true)
  expect(lineaMedida(c, 140)).toBe(`${c.metrica} · independiente · artificialanalysis.ai · 2026-10-18`)
  expect(lineaMedida({ ...c, independiente: false }, 40).endsWith(' · del fabricante')).toBe(true)
  expect(lineaMedida(c).startsWith('Medida: Terminal-Bench')).toBe(true)
})

// ---------------------------------------------------------------------------- animación del panel

const barridos = (arbol: unknown): Nodo[] => textosDe(arbol).filter(t => /^━+$/.test(textoDe(t)))
/** La regla del panel (la caja con el cometa) como texto, o '' si está quieta. */
const reglaConCometa = (arbol: unknown): string => {
  const caja = nodosDe(arbol).find(n => n.type === 'Box' && (n.children ?? []).some(h => typeof h === 'object' && /^━+$/.test(textoDe(h))))

  return caja === undefined ? '' : textoDe(caja)
}

test('animación: pulsar un botón barre la regla durante 1,2 s con un cometa de 8 celdas que avanza, y luego queda quieta', async ($, on) => {
  const { reloj } = await montarPanel($, on)
  const ui = await $.ui.mount(PANE_EN(70))
  expect(barridos(await ui.drawn())).toHaveLength(0)
  await ui.press({ key: 'vista' })
  await reloj.advance(100)
  expect(barridos(await ui.drawn())).toHaveLength(1)
  // el cometa mide 8 celdas (menos en los bordes, donde entra y sale) y se mueve; la regla llena siempre los 69 del panel
  const vistos = new Set<string>()
  let mayor = 0
  for (let k = 0; k < 20; k++) {
    const regla = reglaConCometa(await ui.drawn())
    expect([...regla]).toHaveLength(69)
    vistos.add(regla)
    mayor = Math.max(mayor, [...regla].filter(c => c === '━').length)
    await reloj.advance(45)
  }
  expect(mayor).toBe(8)
  expect(vistos.size).toBeGreaterThanOrEqual(8)
  await reloj.advance(2000)
  expect(barridos(await ui.drawn())).toHaveLength(0)
  expect(textoDe(await ui.drawn())).toContain('─'.repeat(69))
  await ui.unmount()
})

test('animación: acabado el barrido el latido para y no vuelve a dibujar nada; cada pulsación lo enciende otra vez', async ($, on) => {
  const { reloj, dibujos } = await montarPanel($, on)
  const ui = await $.ui.mount(PANE_EN(70))
  await ui.press({ key: 'actualizar' })
  await reloj.advance(300)
  const durante = dibujos()
  await reloj.advance(300)
  expect(dibujos()).toBeGreaterThan(durante)
  await reloj.advance(3000)
  const parado = dibujos()
  await reloj.advance(10_000)
  expect(dibujos()).toBe(parado)
  await ui.press({ key: 'actualizar' })
  await reloj.advance(300)
  expect(dibujos()).toBeGreaterThan(parado)
  await ui.unmount()
})

test('animación: mirando las horas de freebuff el panel enseña un spinner que cambia de cuadro y «mirando horas…»; al acabar vuelve a «N h hoy» y el latido para', async ($, on) => {
  let soltar: () => void = () => undefined
  const espera = new Promise<void>(fin => {
    soltar = fin
  })
  const { reloj } = await montarPanel($, on, {
    horas: async () => {
      await espera

      return salida(JSON.stringify({ horas_restantes: 2, trabajos: [] }))
    },
  })
  const ui = await $.ui.mount(PANE_EN(70))
  const giro = (arbol: unknown): string | undefined => textosDe(arbol).map(textoDe).find(x => /^[⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏]$/.test(x))
  expect(giro(await ui.drawn())).toBeUndefined()
  const pulsado = ui.press({ key: 'fb-horas' })
  await reloj.advance(100)
  const c1 = giro(await ui.drawn())
  expect(c1).toBeDefined()
  expect(textoDe(await ui.drawn())).toContain('mirando horas…')
  await reloj.advance(90)
  const c2 = giro(await ui.drawn())
  expect(c2).toBeDefined()
  expect(c2).not.toBe(c1)
  // pasado el barrido de 1,2 s sigue girando mientras mira
  await reloj.advance(5000)
  expect(giro(await ui.drawn())).toBeDefined()
  soltar()
  await pulsado
  await reloj.advance(500)
  expect(giro(await ui.drawn())).toBeUndefined()
  expect(textoDe(await ui.drawn())).not.toContain('mirando horas…')
  expect(textoDe(await ui.drawn())).toContain('2 h hoy')
  await ui.unmount()
})
