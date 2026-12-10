# freebuff/reparar.py

import os
import sys
import json
import shutil
import subprocess
import urllib.request
import argparse

# Asegurar que freebuff está en el path para importar fb
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fb

def check_pywinpty_pyte():
    ok = True
    missing = []
    try:
        import winpty
    except ImportError:
        ok = False
        missing.append('pywinpty')
    try:
        import pyte
    except ImportError:
        ok = False
        missing.append('pyte')

    if ok:
        print("OK  pywinpty y pyte importables")
        return True
    else:
        print(f"FALLA Módulos faltantes ({', '.join(missing)}) -> python -m pip install --user pywinpty pyte")
        return False

def check_freebuff_cli():
    cmd = shutil.which('freebuff.cmd') or shutil.which('freebuff')
    if not cmd:
        print("FALLA freebuff en el PATH -> npm install -g freebuff (o comprobar PATH de npm)")
        return False

    try:
        target = 'freebuff.cmd' if os.name == 'nt' and shutil.which('freebuff.cmd') else 'freebuff'
        res = subprocess.run([target, '--version'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        if res.returncode == 0 and res.stdout.strip():
            print(f"OK  freebuff en el PATH y versión OK ({res.stdout.strip()})")
            return True
        else:
            print(f"FALLA freebuff --version no devolvió salida válida -> npm install -g freebuff")
            return False
    except Exception as e:
        print(f"FALLA freebuff --version falló ({e}) -> npm install -g freebuff")
        return False

def check_router(arreglar=False):
    url = "http://127.0.0.1:8795/_libre/estado"
    try:
        req = urllib.request.urlopen(url, timeout=5)
        if req.status == 200:
            print("OK  Router vivo en http://127.0.0.1:8795")
            return True
    except Exception:
        pass

    if arreglar:
        print("INFO: Router no responde, intentando arrancarlo con python lanzador/claude_libre.py --router ...")
        root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        lanzador_script = os.path.join(root_dir, "lanzador", "claude_libre.py")
        try:
            kwargs = {}
            if os.name == "nt":
                kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            subprocess.Popen([sys.executable, lanzador_script, "--router"], cwd=root_dir, **kwargs)
            import time
            time.sleep(2)
            req = urllib.request.urlopen(url, timeout=5)
            if req.status == 200:
                print("OK  Router arrancado y vivo")
                return True
        except Exception as e:
            print(f"FALLA Al intentar arrancar el router: {e}")

    print("FALLA Router vivo (http://127.0.0.1:8795/_libre/estado) -> python lanzador/claude_libre.py --router")
    return False

def comparar_archivos_carpeta(origen, destino):
    diferentes = []
    if not os.path.exists(origen):
        return diferentes
    for root, dirs, files in os.walk(origen):
        dirs[:] = [d for d in dirs if d not in ('types', 'node_modules')]
        rel_root = os.path.relpath(root, origen)
        dest_root = os.path.join(destino, rel_root) if rel_root != '.' else destino
        for file in files:
            f_orig = os.path.join(root, file)
            f_dest = os.path.join(dest_root, file)
            if not os.path.exists(f_dest):
                diferentes.append(os.path.join(rel_root, file) if rel_root != '.' else file)
            else:
                try:
                    with open(f_orig, 'rb') as fo, open(f_dest, 'rb') as fd:
                        if fo.read() != fd.read():
                            diferentes.append(os.path.join(rel_root, file) if rel_root != '.' else file)
                except Exception:
                    diferentes.append(os.path.join(rel_root, file) if rel_root != '.' else file)
    return diferentes

def check_mods(arreglar=False, root_dir=None, mods_base=None):
    if root_dir is None:
        root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if mods_base is None:
        mods_base = os.path.expanduser('~/.claude/mods')

    pares = [
        (os.path.join(root_dir, 'mod', 'modelos'), os.path.join(mods_base, 'modelos')),
        (os.path.join(root_dir, 'mod', 'freebuff'), os.path.join(mods_base, 'freebuff'))
    ]

    todo_ok = True
    diferencias_totales = []

    for src, dst in pares:
        mod_nombre = os.path.basename(src)
        diffs = []
        p_src = os.path.join(src, '.claude-plugin', 'plugin.json')
        p_dst = os.path.join(dst, '.claude-plugin', 'plugin.json')
        if os.path.exists(p_src):
            if not os.path.exists(p_dst):
                diffs.append('.claude-plugin/plugin.json')
            else:
                with open(p_src, 'rb') as f1, open(p_dst, 'rb') as f2:
                    if f1.read() != f2.read():
                        diffs.append('.claude-plugin/plugin.json')

        h_src = os.path.join(src, 'hooks')
        if os.path.exists(h_src):
            diffs_hooks = comparar_archivos_carpeta(h_src, os.path.join(dst, 'hooks'))
            for dh in diffs_hooks:
                diffs.append(os.path.join('hooks', dh))

        if diffs:
            todo_ok = False
            diferencias_totales.append((mod_nombre, src, dst, diffs))
            print(f"FALLA Mod {mod_nombre} desactualizado en archivos: {', '.join(diffs)} -> python freebuff/reparar.py --arreglar")
        else:
            print(f"OK  Mod {mod_nombre} al día")

    if not todo_ok and arreglar:
        for mod_nombre, src, dst, diffs in diferencias_totales:
            for d in diffs:
                f_src = os.path.join(src, d)
                f_dst = os.path.join(dst, d)
                os.makedirs(os.path.dirname(f_dst), exist_ok=True)
                shutil.copy2(f_src, f_dst)
            print(f"ARREGLADO Copiados archivos actualizados para el mod {mod_nombre}.")
        print("AVISO Claude Code recarga el mod solo; si no, escribe /reload-plugins")
        return True

    return todo_ok

def check_settings(settings_path=None):
    if settings_path is None:
        settings_path = os.path.expanduser('~/.claude/settings.json')

    if not os.path.exists(settings_path):
        print(f"FALLA settings.json no encontrado en {settings_path}")
        return False

    try:
        with open(settings_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        env_dirs = data.get('env', {}).get('CLAUDE_CODE_PLUGIN_DIRS', '')
        norm_dirs = env_dirs.replace('/', '\\')
        tiene_modelos = 'mods\\modelos' in norm_dirs
        tiene_freebuff = 'mods\\freebuff' in norm_dirs

        if tiene_modelos and tiene_freebuff:
            print("OK  settings.json tiene las rutas de mods en CLAUDE_CODE_PLUGIN_DIRS")
            return True
        else:
            faltan = []
            if not tiene_modelos: faltan.append('mods\\modelos')
            if not tiene_freebuff: faltan.append('mods\\freebuff')
            print(f"FALLA settings.json CLAUDE_CODE_PLUGIN_DIRS le falta incluir: {', '.join(faltan)} -> Añadir manualmente a env.CLAUDE_CODE_PLUGIN_DIRS en {settings_path}")
            return False
    except Exception as e:
        print(f"FALLA al leer settings.json ({e})")
        return False

def check_agent(agent_path=None):
    if agent_path is None:
        agent_path = os.path.expanduser('~/.claude/agents/freebuff.md')

    if not os.path.exists(agent_path):
        print(f"FALLA Agente freebuff.md no encontrado en {agent_path}")
        return False

    try:
        with open(agent_path, 'r', encoding='utf-8') as f:
            content = f.read()

        parts = content.split('---')
        frontmatter = parts[1] if len(parts) >= 2 else ''
        cuerpo = ''.join(parts[2:]) if len(parts) >= 3 else content

        tiene_tools_bash_write = False
        for line in frontmatter.splitlines():
            if line.startswith('tools:'):
                t_val = line.split(':', 1)[1].lower()
                if 'bash' in t_val and 'write' in t_val:
                    tiene_tools_bash_write = True

        menciona_fb = 'fb.py" hacer' in cuerpo or 'fb.py hacer' in cuerpo or 'fb.py' in cuerpo

        if tiene_tools_bash_write and menciona_fb:
            print("OK  Agente freebuff.md configurado correctamente (tools y cuerpo)")
            return True
        else:
            motivos = []
            if not tiene_tools_bash_write: motivos.append("tools debe incluir Bash y Write")
            if not menciona_fb: motivos.append("el cuerpo debe mencionar fb.py hacer")
            print(f"FALLA Agente freebuff.md -> {'; '.join(motivos)} -> Editar {agent_path}")
            return False
    except Exception as e:
        print(f"FALLA al comprobar agente freebuff.md ({e})")
        return False

def check_trabajos_huerfanos(arreglar=False, trabajos_dir=None):
    if trabajos_dir is None:
        trabajos_dir = os.environ.get('FB_TRABAJOS') or os.path.expanduser('~/.freebuff/trabajos')

    if not os.path.exists(trabajos_dir):
        print("OK  No hay directorio de trabajos de freebuff")
        return True

    huerfanos = []
    try:
        for w in os.listdir(trabajos_dir):
            w_path = os.path.join(trabajos_dir, w)
            if not os.path.isdir(w_path):
                continue
            j_path = os.path.join(w_path, 'estado.json')
            if os.path.exists(j_path):
                try:
                    with open(j_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    if data.get('estado') == 'trabajando':
                        pid = data.get('servidor_pid')
                        if not fb.pid_vivo(pid):
                            huerfanos.append((w, j_path, data))
                except Exception:
                    pass
    except Exception as e:
        print(f"FALLA al leer trabajos de freebuff ({e})")
        return False

    if huerfanos:
        for w, j_path, data in huerfanos:
            print(f"FALLA trabajo {w} huérfano (servidor_pid {data.get('servidor_pid')} muerto)")
            if arreglar:
                try:
                    data['estado'] = 'error'
                    data['error'] = 'proceso perdido'
                    with open(j_path, 'w', encoding='utf-8') as f:
                        json.dump(data, f, ensure_ascii=False, indent=2)
                    print(f"ARREGLADO Trabajo {w} marcado como error (proceso perdido).")
                except Exception as e:
                    print(f"ERROR al arreglar trabajo {w}: {e}")
        if arreglar:
            return True
        return False
    else:
        print("OK  No hay trabajos huérfanos")
        return True

def check_horas():
    try:
        root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        fb_script = os.path.join(root_dir, 'freebuff', 'fb.py')
        res = subprocess.run([sys.executable, fb_script, 'estado'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
        print("--- ESTADO FREEBUFF / HORAS ---")
        print(res.stdout.strip())
        if res.stderr.strip():
            print(res.stderr.strip())
        print("-------------------------------")
        return True
    except Exception as e:
        print(f"FALLA al obtener horas/estado de freebuff ({e})")
        return False

def main():
    parser = argparse.ArgumentParser(description="Diagnosticar y arreglar el sistema de modelos gratis y freebuff")
    parser.add_argument('modo', nargs='?', default='diagnostico', help="diagnostico")
    parser.add_argument('--arreglar', action='store_true', help="Aplicar arreglos automáticos seguros")
    parser.add_argument('--horas', action='store_true', help="Mostrar horas restantes ejecutando fb.py estado")
    args = parser.parse_args()

    arreglar = args.arreglar or (args.modo == 'arreglar')

    ok_count = 0
    fail_count = 0

    def run_check(func, *pargs, **kwargs):
        nonlocal ok_count, fail_count
        res = func(*pargs, **kwargs)
        if res:
            ok_count += 1
        else:
            fail_count += 1

    print("=== DIAGNÓSTICO DE FREEBUFF Y MODELOS LIBRES ===")
    run_check(check_pywinpty_pyte)
    run_check(check_freebuff_cli)
    run_check(check_router, arreglar=arreglar)
    run_check(check_mods, arreglar=arreglar)
    run_check(check_settings)
    run_check(check_agent)
    run_check(check_trabajos_huerfanos, arreglar=arreglar)

    if args.horas:
        check_horas()

    print(f"RESUMEN: {ok_count} ok, {fail_count} fallan")
    sys.exit(0 if fail_count == 0 else 1)

if __name__ == '__main__':
    main()
