# tests/check_reparar.py

import os
import sys
import tempfile
import json
import shutil
import subprocess

# Añadir freebuff al path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'freebuff')))
import reparar

def test_comparar_mods():
    print("Ejecutando test_comparar_mods...")
    with tempfile.TemporaryDirectory() as tmpdir:
        root_test = os.path.join(tmpdir, 'repo')
        mods_test = os.path.join(tmpdir, 'mods')

        # Crear estructura de origen y destino
        os.makedirs(os.path.join(root_test, 'mod', 'modelos', '.claude-plugin'))
        os.makedirs(os.path.join(root_test, 'mod', 'modelos', 'hooks'))
        os.makedirs(os.path.join(root_test, 'mod', 'freebuff', '.claude-plugin'))
        os.makedirs(os.path.join(root_test, 'mod', 'freebuff', 'hooks'))

        os.makedirs(os.path.join(mods_test, 'modelos', '.claude-plugin'))
        os.makedirs(os.path.join(mods_test, 'modelos', 'hooks'))
        os.makedirs(os.path.join(mods_test, 'freebuff', '.claude-plugin'))
        os.makedirs(os.path.join(mods_test, 'freebuff', 'hooks'))

        # Archivo igual
        plugin_content = b'{"name": "test"}'
        with open(os.path.join(root_test, 'mod', 'modelos', '.claude-plugin', 'plugin.json'), 'wb') as f:
            f.write(plugin_content)
        with open(os.path.join(mods_test, 'modelos', '.claude-plugin', 'plugin.json'), 'wb') as f:
            f.write(plugin_content)

        # Archivo hooks distinto
        hook_orig = os.path.join(root_test, 'mod', 'modelos', 'hooks', 'run.py')
        hook_inst = os.path.join(mods_test, 'modelos', 'hooks', 'run.py')

        with open(hook_orig, 'wb') as f:
            f.write(b'print("nuevo")')
        with open(hook_inst, 'wb') as f:
            f.write(b'print("viejo")')

        # Comprobar que detecta fallo
        res = reparar.check_mods(arreglar=False, root_dir=root_test, mods_base=mods_test)
        assert res is False, "Debería fallar porque los hooks difieren"

        # Comprobar que con --arreglar copia el archivo
        res_arreglar = reparar.check_mods(arreglar=True, root_dir=root_test, mods_base=mods_test)
        assert res_arreglar is True, "Debería retornar True tras arreglar"

        with open(hook_inst, 'rb') as f:
            contenido_copiado = f.read()
        assert contenido_copiado == b'print("nuevo")', "El archivo instalado debe haberse actualizado"

    print("test_comparar_mods pasado con éxito.")

def test_trabajos_huerfanos():
    print("Ejecutando test_trabajos_huerfanos...")
    with tempfile.TemporaryDirectory() as tmpdir:
        trabajos_dir = os.path.join(tmpdir, 'trabajos')

        # Trabajo 1: servidor_pid con proceso inexistente (ej. 999999)
        t_huerfano = os.path.join(trabajos_dir, 'trabajo_huerfano')
        os.makedirs(t_huerfano)
        estado_huerfano = {
            'id': 'trabajo_huerfano',
            'estado': 'trabajando',
            'servidor_pid': 999999
        }
        with open(os.path.join(t_huerfano, 'estado.json'), 'w', encoding='utf-8') as f:
            json.dump(estado_huerfano, f)

        # Trabajo 2: servidor_pid con el proceso actual (vivo)
        t_vivo = os.path.join(trabajos_dir, 'trabajo_vivo')
        os.makedirs(t_vivo)
        estado_vivo = {
            'id': 'trabajo_vivo',
            'estado': 'trabajando',
            'servidor_pid': os.getpid()
        }
        with open(os.path.join(t_vivo, 'estado.json'), 'w', encoding='utf-8') as f:
            json.dump(estado_vivo, f)

        # Diagnóstico detecta huérfano
        res = reparar.check_trabajos_huerfanos(arreglar=False, trabajos_dir=trabajos_dir)
        assert res is False, "Debería detectar huérfano y retornar False"

        # Arreglar marca el huérfano como error
        res_arr = reparar.check_trabajos_huerfanos(arreglar=True, trabajos_dir=trabajos_dir)
        assert res_arr is True, "Debería retornar True tras marcar el huérfano como error"

        with open(os.path.join(t_huerfano, 'estado.json'), 'r', encoding='utf-8') as f:
            data_h = json.load(f)
        assert data_h['estado'] == 'error', "El trabajo huérfano debe pasar a estado error"
        assert data_h['error'] == 'proceso perdido', "Debe indicar error proceso perdido"

        with open(os.path.join(t_vivo, 'estado.json'), 'r', encoding='utf-8') as f:
            data_v = json.load(f)
        assert data_v['estado'] == 'trabajando', "El trabajo vivo no debe modificarse"

    print("test_trabajos_huerfanos pasado con éxito.")

def test_settings_json():
    print("Ejecutando test_settings_json...")
    with tempfile.TemporaryDirectory() as tmpdir:
        settings_path = os.path.join(tmpdir, 'settings.json')

        # settings sin freebuff
        settings_data = {
            "env": {
                "CLAUDE_CODE_PLUGIN_DIRS": "__HOME__\\.claude\\mods\\modelos"
            }
        }
        with open(settings_path, 'w', encoding='utf-8') as f:
            json.dump(settings_data, f)

        contenido_antes = json.dumps(settings_data)

        # Comprobar que da False
        res = reparar.check_settings(settings_path=settings_path)
        assert res is False, "Debería fallar porque falta la ruta de freebuff"

        # Verificar que el archivo NO ha sido modificado por el script
        with open(settings_path, 'r', encoding='utf-8') as f:
            contenido_despues = f.read()
        assert json.loads(contenido_despues) == settings_data, "settings.json nunca debe ser modificado por reparar"

    print("test_settings_json pasado con éxito.")

def test_cli_reparar():
    print("Ejecutando test_cli_reparar...")
    reparar_script = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'freebuff', 'reparar.py'))
    res = subprocess.run([sys.executable, reparar_script], capture_output=True, text=True)

    salida = res.stdout
    assert "RESUMEN:" in salida, "La salida debe contener la línea RESUMEN:"
    print("test_cli_reparar pasado con éxito.")

if __name__ == '__main__':
    test_comparar_mods()
    test_trabajos_huerfanos()
    test_settings_json()
    test_cli_reparar()
    print("COMPROBADOS 4")
