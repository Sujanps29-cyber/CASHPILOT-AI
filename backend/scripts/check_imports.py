import subprocess,sys
for module in ('shared','finance','analytics','predictions','forecasting','optimization','twin','advanced','maintenance','validation','main','demo'):
    subprocess.run([sys.executable,'-c',f'import app.{module}'],check=True)
    print(module, 'OK')
