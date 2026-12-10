/** Una fila de un nivel, tal como la devuelve el router en /_libre/estado. */
export type Fila = {
  alias: string
  id: string
  proveedor: string
  ctx: number | null
  fijado: boolean
  clave: boolean
  enfriado: boolean
  motivo: string | null
  /** segundos que faltan para que vuelva a intentarse */
  reintento_en: number
  ok: number
  err: number
  tokens_in: number
  tokens_out: number
  ultimo_ok: string | null
  ultimo_error: string | null
}

export type EstadoRouter = {
  modo: 'libre' | 'anthropic'
  auto_libre: boolean
  fijados: Record<string, string>
  nota: string
  pid: number
  alias_claude: Record<string, string>
  niveles: Record<string, Fila[]>
  cuotas: { openrouter?: { gratis_dia: { used: number; limit: number; remaining: number } | null; es_gratuita: boolean | null } } | null
  version: string
  /** potencia (nota publicada) o fiable (prueba propia); los routers viejos no lo mandan */
  orden?: string
  /** la cadena de cada nivel en el orden en que se prueba, con su nota y si está libre */
  cadena?: Record<string, FilaCadena[]>
}

/** Una fila de la cadena de un nivel en /_libre/estado: el modelo, su nota publicada y si está libre ahora. */
export type FilaCadena = { id: string; nota: number | null; estado: string }

/** Un modelo de freebuff de listas/potencia.json: su nombre en el selector, la nota de código y las horas que pide. */
export type ModeloFreebuff = { nombre: string; nota: number | null; multiplicador: number }

/** on: todo agente de código a freebuff; auto: al más potente entre router y freebuff; off: nada a freebuff. */
export type ModoFreebuff = 'on' | 'off' | 'auto'

/** Lo que el panel enseña de freebuff: modo y modelo fijado (~/.freebuff/modo.json), horas (horas.json) y sus modelos. */
export type PanelFreebuff = {
  modo: ModoFreebuff
  modelo: string | null
  horas: number | null
  /** cuándo se leyeron las horas, «dd-mm HH:MM» */
  hora: string | null
  modelos: ModeloFreebuff[]
  /** true mientras fb.py estado mira las horas */
  mirando: boolean
}

/** Un modelo de opencode de listas/potencia.json (oc:*): su nombre para `opencode -m`, la nota de código y cómo está hoy. */
export type ModeloOpencode = {
  nombre: string
  nota: number | null
  /** «listo · probado HH:MM», «<motivo> · HH:MM» (falló hace menos de 3 h) o «sin probar» */
  estado: string
  /** false solo si falló hace menos de 3 h (en modo auto se salta) */
  libre: boolean
}

/** Igual que freebuff: on = todo agente de código a opencode; auto = al más potente entre router, freebuff y opencode; off = nada. */
export type ModoOpencode = 'on' | 'off' | 'auto'

/** Lo que el panel enseña de opencode: modo y modelo fijado (~/.opencode-mod/modo.json) y sus modelos con la disponibilidad de disponibles.json. */
export type PanelOpencode = {
  modo: ModoOpencode
  modelo: string | null
  modelos: ModeloOpencode[]
}

/** Una fila de la lista de código del panel: un modelo del router, de freebuff o de opencode. */
export type FilaCodigo = { quien: 'router' | 'freebuff' | 'opencode'; id: string; nota: number | null; estado: string; libre: boolean; fijado: boolean }

export type FilaCategoria = {
  puesto: number
  modelo: string
  laboratorio?: string
  puntuacion: string
  abierto?: boolean
  gratis_ahora: { via: string; id: string; limites?: string; verificado?: string }[]
  en_catalogo: string | null
  notas?: string
}

export type Categoria = {
  id: string
  titulo: string
  para_que_sirve: string
  metrica: string
  fuente_url: string
  fecha_dato: string
  independiente: boolean
  filas: FilaCategoria[]
}

export type Vista = 'niveles' | 'listas'

/** Cómo sale esta sesión de Claude Code: directa a Anthropic, por el router en modo híbrido, o fijada en libre. */
export type Sesion = 'directa' | 'router' | 'libre'

/** El «modo free» activo: reparte casi todos los subagentes a modelos gratis. 'tarea' caduca a las 4 horas. */
export type ModoFree = { ambito: 'tarea' | 'sesion'; desde: number }

declare module 'claude-code' {
  interface PluginState {
    /** Lo que el mod cerebro publica y este mod solo lee: una fila por agente que clasifica. */
    cerebro: {
      historial: unknown
    }
    modelos: {
      estado: EstadoRouter | null
      /** por qué no hay estado (el router no responde) */
      fallo: string | null
      vista: Vista
      nivelSel: string
      listas: Categoria[] | null
      catSel: string | null
      sesion: Sesion
      reloj: number
      /** true cuando este mod llevó la sesión al router con $.env.set */
      rutaMod: boolean
      /** el «modo free» activo, o null cuando los agentes siguen el reparto normal */
      modoFree: ModoFree | null
      /** cuántos agentes salieron por cada nivel libre mientras el modo free repartía */
      repartoFree: Record<string, number>
      /** freebuff en la lista de código del panel; null hasta la primera lectura */
      freebuff: PanelFreebuff | null
      /** opencode en la lista de código del panel; null hasta la primera lectura */
      opencode: PanelOpencode | null
    }
  }
}
