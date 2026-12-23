# lang/test_cli.py
"""Tests de la CLI principal (main.py) usando pytest + capsys."""

import pytest
import tempfile
import os
from cli.main import main


# Especies de prueba simples
URUK_SIMPLE = """creature Uruk
faction isengard
health 10
vision 3
lifespan 50
start:
wait(1)
"""

ORC_SIMPLE = """creature Orc
faction mordor
health 8
vision 2
lifespan 40
start:
wait(1)
"""


def write_temp_file(content, suffix=".ins"):
    """Crea un archivo temporal y retorna su path."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=suffix, delete=False, encoding="utf-8") as f:
        f.write(content)
        return f.name


def cleanup_file(path):
    """Elimina archivo temporal si existe."""
    try:
        os.unlink(path)
    except OSError:
        pass


def run_main(args):
    """Ejecuta main() y retorna (exit_code, stdout, stderr).
    
    Como main() usa raise SystemExit(code), capturamos la excepción.
    """
    import sys
    from io import StringIO
    
    old_stdout = sys.stdout
    old_stderr = sys.stderr
    sys.stdout = StringIO()
    sys.stderr = StringIO()
    try:
        main(args)
        exit_code = 0
    except SystemExit as e:
        exit_code = e.code if e.code is not None else 0
    finally:
        stdout = sys.stdout.getvalue()
        stderr = sys.stderr.getvalue()
        sys.stdout = old_stdout
        sys.stderr = old_stderr
    return exit_code, stdout, stderr


class TestCLI:
    """Tests de la función main() de la CLI."""

    def test_valid_two_species(self, capsys):
        """Ejecución exitosa con 2 especies."""
        uruk = write_temp_file(URUK_SIMPLE)
        orc = write_temp_file(ORC_SIMPLE)
        try:
            exit_code, out, err = run_main([uruk, orc, "--ticks", "5"])
            assert exit_code == 0
            assert "Uruk" in out and "Orc" in out
            assert "nace en" in out
            assert "fin en tick" in out
        finally:
            cleanup_file(uruk)
            cleanup_file(orc)

    def test_ticks_zero_rejected(self):
        """--ticks 0 debe fallar con código 1."""
        uruk = write_temp_file(URUK_SIMPLE)
        try:
            exit_code, out, err = run_main([uruk, "--ticks", "0"])
            assert exit_code == 1
            assert "--ticks debe ser >= 1" in err
        finally:
            cleanup_file(uruk)

    def test_width_negative_rejected(self):
        """--width -5 debe fallar con código 1."""
        uruk = write_temp_file(URUK_SIMPLE)
        try:
            exit_code, out, err = run_main([uruk, "--width", "-5"])
            assert exit_code == 1
            assert "--width debe ser >= 1" in err
        finally:
            cleanup_file(uruk)

    def test_height_zero_rejected(self):
        """--height 0 debe fallar con código 1."""
        uruk = write_temp_file(URUK_SIMPLE)
        try:
            exit_code, out, err = run_main([uruk, "--height", "0"])
            assert exit_code == 1
            assert "--height debe ser >= 1" in err
        finally:
            cleanup_file(uruk)

    def test_nonexistent_file(self):
        """Archivo .ins inexistente debe fallar con código 1."""
        exit_code, out, err = run_main(["no_existe.ins"])
        assert exit_code == 1
        assert "no se pudo leer" in err

    def test_semantically_invalid_species(self):
        """Archivo .ins con error semántico (falta health) debe fallar."""
        invalid = """creature X
faction f
vision 2
lifespan 10
start:
wait(1)
"""
        path = write_temp_file(invalid)
        try:
            exit_code, out, err = run_main([path])
            assert exit_code == 1
            assert "falta la clave obligatoria 'health'" in err
        finally:
            cleanup_file(path)

    def test_no_files(self):
        """Sin archivos .ins debe fallar (argparse nargs='+')."""
        exit_code, out, err = run_main([])
        assert exit_code == 2  # argparse error = exit code 2
        assert "archivo.ins" in err

    def test_deterministic_seed(self):
        """Mismo seed produce misma simulación."""
        uruk = write_temp_file(URUK_SIMPLE)
        orc = write_temp_file(ORC_SIMPLE)
        try:
            # Primera corrida
            exit_code1, out1, err1 = run_main([uruk, orc, "--ticks", "10", "--seed", "42"])
            assert exit_code1 == 0
            
            # Segunda corrida con mismo seed
            exit_code2, out2, err2 = run_main([uruk, orc, "--ticks", "10", "--seed", "42"])
            assert exit_code2 == 0
            
            assert out1 == out2  # Misma salida = determinista
        finally:
            cleanup_file(uruk)
            cleanup_file(orc)


class TestCLIAdditional:
    def test_invalid_species_is_skipped_while_valid_runs(self):
        """Un .ins roto se reporta y las demás especies siguen simulando."""
        valid = write_temp_file(URUK_SIMPLE)
        invalid = write_temp_file("creature X\nfaction f\nhealth 10\nvision 2\nlifespan 10\nstart:\nbogus(1)\n")
        try:
            exit_code, out, err = run_main([valid, invalid, "--ticks", "1", "--seed", "1"])
            assert exit_code == 0
            assert "Uruk" in out and "nace en" in out
            assert "bogus" in err and "acción desconocida" in err
        finally:
            cleanup_file(valid)
            cleanup_file(invalid)

    def test_all_invalid_species_exit_one(self):
        """Si todas las especies son inválidas, sale con código 1."""
        invalid = write_temp_file("creature X\nstart:\nwait(1)\n")
        try:
            exit_code, out, err = run_main([invalid])
            assert exit_code == 1
            assert "no hay especies" in err
        finally:
            cleanup_file(invalid)

    def test_default_resources_do_not_report_missing_dirs(self):
        """Con los recursos base del repo no hay errores de directorio faltante."""
        uruk = write_temp_file(URUK_SIMPLE)
        try:
            exit_code, out, err = run_main([uruk, "--ticks", "1", "--seed", "1"])
            assert exit_code == 0
            assert "directorio de terrenos no encontrado" not in err
            assert "directorio de objetos no encontrado" not in err
            assert "directorio de mapas no encontrado" not in err
        finally:
            cleanup_file(uruk)


    def test_health_above_initial_is_shown_without_max(self):
        """La vida no tiene tope: el resumen muestra hp actual, sin /inicial."""
        healer = write_temp_file("""creature Healer
faction f
health 10
vision 2
lifespan 20
start:
consume(0, 0, 0, 100)
goto start
""")
        try:
            exit_code, out, err = run_main([healer, "--ticks", "1", "--seed", "1"])
            assert exit_code == 0, err
            assert "hp 109 " in out, out
            assert "109/" not in out, out
        finally:
            cleanup_file(healer)

    def test_root_main_delegates_to_cli(self):
        """El main.py raíz delega en la CLI."""
        import subprocess, sys
        uruk = write_temp_file(URUK_SIMPLE)
        try:
            root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            result = subprocess.run(
                [sys.executable, os.path.join(root, "main.py"), uruk, "--ticks", "1"],
                cwd=root, capture_output=True, text=True, timeout=15,
            )
            assert result.returncode == 0, result.stderr
            assert "Uruk" in result.stdout
        finally:
            cleanup_file(uruk)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])