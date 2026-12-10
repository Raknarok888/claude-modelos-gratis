declare module 'claude-code' {
  interface PluginState {
    /** Lo que el mod cerebro publica y este mod solo lee: una fila por agente que clasifica. */
    cerebro: {
      historial: unknown
    }
    opencode: {
      /** cuántos agentes mandó este mod a opencode en esta sesión */
      mandados: Mandados
      /** true cuando ya se avisó de que falta el router (se avisa una vez por sesión) */
      avisado: boolean
      /** la última decisión del modo auto entre el router y opencode */
      veredicto: Veredicto | null
      /** la conversación de la pestaña de la consola lateral (viene de consola.py estado/seguir) */
      consola: ConsolaConv
      /** el trabajo que se sigue: de dónde leer el progreso y si ya se escribió su línea en el chat */
      seguimiento: ConsolaSeg
      /** lo que hay escrito en el campo de la pestaña */
      campo: string
    }
  }
}

/** Cuántos agentes salieron a opencode en la sesión. */
export type Mandados = number

/** Quién hizo el último agente de código en modo auto y con qué notas. */
export type Veredicto = {
  quien: 'opencode' | 'router'
  nota_router: number | null
  modelo_router: string | null
  nota_opencode: number | null
  modelo_opencode: string | null
}

/** Un mensaje de la pestaña (o una nota suelta como «carpeta cambiada a …»). */
export type ConsolaMsg = {
  trabajoId: string | null
  texto: string
  /** trabajando | hecho | parado | plazo | fallo | nota (lo que dice consola.py) */
  estado: string
  /** el progreso en vivo, acumulado */
  progreso: string
  /** la respuesta completa del motor */
  final: string
  archivos: string[]
  aviso: string
}

/** Lo que muestra la pestaña: carpeta y mensajes. */
export type ConsolaConv = { cwd: string; msgs: ConsolaMsg[] }

/** El seguimiento del trabajo en marcha. */
export type ConsolaSeg = { trabajoId: string | null; desde: number; logueado: boolean }
