"""Run the audited FAPESP notebook suite in an isolated Python/Colab runtime.

Use a fresh environment with IPython, requests, beautifulsoup4, pandas,
plotly, matplotlib, seaborn, lxml, jinja2, wordcloud, ipywidgets, openpyxl,
scikit-learn, scipy, dateparser, tqdm and nltk preinstalled. Run against the
exact reviewed commit. This only tests the public-data paths at their usual
page limits; Drive, browser-based collection and exports to the browser are
not enabled. Do not run unreviewed notebook versions with this helper.

    python scripts/validar_colabs.py --checkout /path/to/reviewed-checkout
"""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed


def run_cells(path):
    from IPython.core.interactiveshell import InteractiveShell
    shell = InteractiveShell.instance()
    errors, warnings = [], []
    count = 0
    for i, cell in enumerate(json.loads(path.read_text(encoding="utf-8"))["cells"]):
        if cell["cell_type"] != "code":
            continue
        source = "".join(cell["source"])
        if not source.strip():
            continue
        count += 1
        source = source.replace("SALVAR_RESULTADOS_NO_DRIVE = True", "SALVAR_RESULTADOS_NO_DRIVE = False")
        source = source.replace('MODO = "completo"', 'MODO = "rapido"')
        source = source.replace("/content", str(Path.cwd()))
        if "apt-get " in source:
            source = 'assert not RUN_SELENIUM, "Instalação do sistema desabilitada neste teste"'
        source = "\n".join(
            line[: len(line) - len(line.lstrip())] + "pass  # dependências preparadas externamente"
            if re.match(r"^\s*[!%].*pip install", line) else line
            for line in source.split("\n")
        )
        source = re.sub(
            r'subprocess\.run\(\[sys\.executable,\s*"-m",\s*"pip",\s*"install",.*?\],\s*check=True\)',
            "None", source, flags=re.S,
        )
        source = re.sub(
            r'subprocess\.check_call\(\[sys\.executable,\s*"-m",\s*"pip",\s*"install",.*?\]\)',
            "None", source, flags=re.S,
        )
        source = source.replace(
            "from google.colab import files",
            'files = type("ArquivosLocais", (), {"download": staticmethod(lambda *a: None)})',
        )
        captured = io.StringIO()
        try:
            with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
                result = shell.run_cell(source, store_history=False)
                error = result.error_before_exec or result.error_in_exec
            if error:
                errors.append((i, type(error).__name__, str(error)[:200]))
        except Exception as error:
            errors.append((i, type(error).__name__, str(error)[:200]))
        for line in captured.getvalue().splitlines():
            if re.search(r"403 Client Error|coleta.*indispon.vel|No such file.*Captura|0 (?:notícias|registros) coletad", line, re.I):
                warnings.append(line[:250])
    print(json.dumps({"celulas": count, "erros": errors, "avisos": warnings}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--only", help="Match this substring in a notebook path")
    parser.add_argument("--jobs", type=int, default=4, choices=range(1, 6))
    parser.add_argument("--timeout", type=int, default=240)
    parser.add_argument("--_worker", type=Path, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options._worker:
        run_cells(options._worker)
        return
    checkout = options.checkout.resolve() if options.checkout else Path.cwd()
    paths = sorted(p for p in checkout.rglob("*.ipynb") if not options.only or options.only in str(p.relative_to(checkout)))
    if not paths:
        parser.error("No notebooks match this selection.")
    with tempfile.TemporaryDirectory(prefix="fapesp-health-") as tmp:
        def launch(path):
            rel = str(path.relative_to(checkout))
            with tempfile.TemporaryDirectory(dir=tmp) as cwd:
                try:
                    p = subprocess.run(
                        [sys.executable, str(Path(__file__).resolve()), "--_worker", str(path)],
                        cwd=cwd, text=True, capture_output=True, timeout=options.timeout,
                        env={**os.environ, "MPLBACKEND": "Agg", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"},
                    )
                    result = json.loads(p.stdout.splitlines()[-1]) if p.returncode == 0 and p.stdout.strip() else {"process_error": p.stderr[-1000:]}
                except subprocess.TimeoutExpired:
                    result = {"timeout": options.timeout}
                return {"notebook": rel, **result}
        with ThreadPoolExecutor(max_workers=options.jobs) as workers:
            for f in as_completed([workers.submit(launch, p) for p in paths]):
                print(json.dumps(f.result(), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
