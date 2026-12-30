how to run: 
python -m venv .venv
source .venv/bin/activate  
pip install -r requirements.txt
uvicorn app.main:app           
python evaluate.py               
python -m pytest -q
python simulator.py 1000000010026  