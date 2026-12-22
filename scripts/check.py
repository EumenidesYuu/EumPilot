"""Run independent suites in fresh processes so app globals never cross suites."""
import os, subprocess, sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
os.chdir(root)
(root / 'work').mkdir(exist_ok=True)
env = {k:v for k,v in os.environ.items() if not k.startswith(('OP21_', 'OP22_', 'MODEL_', 'LANGCHAIN_', 'LANGSMITH_', 'DASHSCOPE_', 'FEISHU_', 'CREATIVE_', 'DEEPSEEK_'))}
env.update(PYTHONPATH=str(root/'backend/engine'), PYTHON_DOTENV_DISABLED='1', PYTHONUTF8='1')
if sys.argv[1:] == ["--replay"]:
    env["OFFICE_REPLAY"] = "1"
    sys.exit(subprocess.call([sys.executable, "-m", "pytest", "-q", "-s",
                              "--tb=short", "tests/test_company.py"], env=env))
failed = False
for suite in [['test_company'], ['test_bi','test_creative']]:
    result = subprocess.run([sys.executable, '-m', 'pytest', '-q', '--tb=short', *['tests/'+s+'.py' for s in suite]], env=env)
    failed |= bool(result.returncode)
sys.exit(int(failed))
