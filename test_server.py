import subprocess
import time
import requests
import sys

def test_server():
    print("Launching FastAPI Server via Uvicorn subprocess...")
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--port", "8085", "--host", "127.0.0.1"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )
    
    # Wait for server to start
    time.sleep(4)
    
    try:
        # 1. Test dashboard-summary
        print("Testing GET /api/dashboard-summary?state=Karnataka...")
        res_sum = requests.get("http://127.0.0.1:8085/api/dashboard-summary?state=Karnataka")
        print(f"Response status: {res_sum.status_code}")
        assert res_sum.status_code == 200
        data_sum = res_sum.json()
        assert data_sum["status"] == "success"
        assert "kpis" in data_sum
        assert "history" in data_sum
        print("  KPIs found:", list(data_sum["kpis"].keys()))
        print("  History length:", len(data_sum["history"]))
        
        # 2. Test drivers
        print("Testing GET /api/drivers?state=Karnataka...")
        res_drv = requests.get("http://127.0.0.1:8085/api/drivers?state=Karnataka")
        print(f"Response status: {res_drv.status_code}")
        assert res_drv.status_code == 200
        data_drv = res_drv.json()
        assert data_drv["status"] == "success"
        assert len(data_drv["drivers"]) > 0
        print("  Drivers found:", [d["feature"] for d in data_drv["drivers"]])
        
        # 3. Test forecast
        print("Testing GET /api/forecast?state=Karnataka...")
        res_fc = requests.get("http://127.0.0.1:8085/api/forecast?state=Karnataka&marketing_spend_pct=10&discount_pct=5")
        print(f"Response status: {res_fc.status_code}")
        assert res_fc.status_code == 200
        data_fc = res_fc.json()
        assert data_fc["status"] == "success"
        assert len(data_fc["forecast"]) == 26
        print("  Forecast data structure validated successfully!")
        
        print("Server integration verification PASSED!")
    except Exception as e:
        print("Integration test FAILED!")
        print(str(e))
        process.terminate()
        sys.exit(1)
    finally:
        print("Terminating server process...")
        process.terminate()
        process.wait()

if __name__ == "__main__":
    test_server()
