import os
import shutil
import pandas as pd
from fastapi import FastAPI, UploadFile, File, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.ml_engine import SalesForecaster

app = FastAPI(
    title="AI Sales Forecasting & Growth Recommendation API",
    description="Backend API running RandomForest predictive modeling and business simulators.",
    version="1.0.0"
)

# Enable CORS for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize SalesForecaster
# Path is relative to the backend folder
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(BASE_DIR, "historical_sales.csv")
forecaster = SalesForecaster(data_path=DATA_PATH)
forecaster.train()

class ScenarioAdjustments(BaseModel):
    marketing_spend_pct: float = 0.0
    discount_pct: float = 0.0
    price_pct: float = 0.0
    competitor_price_pct: float = 0.0

@app.get("/api/dashboard-summary")
def get_dashboard_summary(state: str = Query("ALL")):
    """Returns top-level KPIs, historical statistics, and default forecast metrics."""
    try:
        if forecaster.model is None:
            forecaster.train()
            
        if state == "ALL":
            hist_df = forecaster.df
            # Group by Date and sum/average columns
            agg_df = hist_df.groupby("Date").agg({
                "Sales_Revenue": "sum",
                "Marketing_Spend": "sum",
                "Discount_Level": "mean"
            }).reset_index()
            total_rev = float(hist_df["Sales_Revenue"].sum())
            avg_rev = float(agg_df["Sales_Revenue"].mean())
            total_mkt = float(hist_df["Marketing_Spend"].sum())
            avg_discount = float(agg_df["Discount_Level"].mean())
        else:
            state_df = forecaster.df[forecaster.df["State"] == state]
            total_rev = float(state_df["Sales_Revenue"].sum())
            avg_rev = float(state_df["Sales_Revenue"].mean())
            total_mkt = float(state_df["Marketing_Spend"].sum())
            avg_discount = float(state_df["Discount_Level"].mean())
        
        # Default scenario (no adjustments)
        default_forecast = forecaster.simulate_forecast(weeks_ahead=26, state=state)
        forecast_total = sum(f["sales"] for f in default_forecast)
        
        # Get historical data
        history = forecaster.get_historical_data(state=state)
        
        return {
            "status": "success",
            "kpis": {
                "total_historical_revenue": total_rev,
                "average_weekly_revenue": avg_rev,
                "total_historical_marketing": total_mkt,
                "average_historical_discount": avg_discount,
                "projected_6month_revenue": forecast_total,
                "model_r2_score": forecaster.metrics.get("R2", 0.0),
                "model_mape": forecaster.metrics.get("MAPE", 0.0)
            },
            "history": history
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/forecast")
def get_forecast(adjustments: ScenarioAdjustments, state: str = Query("ALL")):
    """Generates a scenario-based forecast using model adjustments."""
    try:
        adj_dict = adjustments.model_dump()
        forecast = forecaster.simulate_forecast(weeks_ahead=26, adjustments=adj_dict, state=state)
        return {
            "status": "success",
            "forecast": forecast
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/forecast")
def get_forecast_get(
    marketing_spend_pct: float = Query(0.0),
    discount_pct: float = Query(0.0),
    price_pct: float = Query(0.0),
    competitor_price_pct: float = Query(0.0),
    state: str = Query("ALL")
):
    """GET version of scenario forecasting for quick UI fetches."""
    try:
        adj_dict = {
            "marketing_spend_pct": marketing_spend_pct,
            "discount_pct": discount_pct,
            "price_pct": price_pct,
            "competitor_price_pct": competitor_price_pct
        }
        forecast = forecaster.simulate_forecast(weeks_ahead=26, adjustments=adj_dict, state=state)
        return {
            "status": "success",
            "forecast": forecast
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/drivers")
def get_drivers(state: str = Query("ALL")):
    """Returns feature importances and correlations with sales."""
    try:
        importances = forecaster.feature_importances
        correlations = forecaster.get_correlations(state=state)
        
        # Sort factors by importance
        sorted_drivers = []
        for feat in forecaster.features:
            sorted_drivers.append({
                "feature": feat,
                "importance": importances.get(feat, 0.0),
                "correlation": correlations.get(feat, 0.0)
            })
        sorted_drivers = sorted(sorted_drivers, key=lambda x: x["importance"], reverse=True)
        
        return {
            "status": "success",
            "drivers": sorted_drivers
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/recommendations")
def get_recommendations(
    marketing_spend_pct: float = Query(0.0),
    discount_pct: float = Query(0.0),
    price_pct: float = Query(0.0),
    competitor_price_pct: float = Query(0.0),
    state: str = Query("ALL")
):
    """Returns AI recommendations dynamically computed based on current adjustments."""
    try:
        adj_dict = {
            "marketing_spend_pct": marketing_spend_pct,
            "discount_pct": discount_pct,
            "price_pct": price_pct,
            "competitor_price_pct": competitor_price_pct
        }
        recs = forecaster.generate_recommendations(current_adjustments=adj_dict, state=state)
        return {
            "status": "success",
            "recommendations": recs
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/retrain")
async def retrain_model(file: UploadFile = File(...)):
    """Uploads a new historical dataset CSV, validates columns, and retrains the model."""
    global forecaster
    try:
        # Check file extension
        if not file.filename.endswith(".csv"):
            raise HTTPException(status_code=400, detail="Only CSV files are supported.")
            
        # Write to temporary file first to validate
        temp_path = os.path.join(BASE_DIR, "temp_upload.csv")
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        try:
            df = pd.read_csv(temp_path)
        except Exception as e:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            raise HTTPException(status_code=400, detail=f"Failed to parse CSV: {str(e)}")
            
        # Validate required columns
        required_cols = ["Date", "Sales_Revenue"] + forecaster.features
        missing_cols = [col for col in required_cols if col not in df.columns]
        
        if missing_cols:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            raise HTTPException(
                status_code=400, 
                detail=f"Missing required columns in CSV: {', '.join(missing_cols)}"
            )
            
        # Overwrite the active historical sales file
        if os.path.exists(DATA_PATH):
            # Backup original
            shutil.copyfile(DATA_PATH, DATA_PATH + ".bak")
            
        shutil.move(temp_path, DATA_PATH)
        
        # Reload and retrain
        forecaster = SalesForecaster(data_path=DATA_PATH)
        metrics = forecaster.train()
        
        return {
            "status": "success",
            "message": "Model retrained successfully with the new dataset.",
            "metrics": metrics
        }
        
    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Mount frontend files (index.html, styles.css, app.js)
frontend_dir = os.path.join(os.path.dirname(BASE_DIR), "frontend")
if os.path.exists(frontend_dir):
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
else:
    # Create directory if missing (will be filled next)
    os.makedirs(frontend_dir, exist_ok=True)
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
