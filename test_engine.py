import os
import sys
from ml_engine import SalesForecaster

def test_engine():
    print("Testing ML Engine...")
    forecaster = SalesForecaster()
    
    # Test dataset path and dimensions
    print(f"Data file exists: {os.path.exists(forecaster.data_path)}")
    assert len(forecaster.df) == 936, f"Expected 936 rows, got {len(forecaster.df)}"
    assert "State" in forecaster.df.columns, "State column should exist in dataframe"
    
    # Test training
    metrics = forecaster.train()
    print("Model Evaluation Metrics:")
    for k, v in metrics.items():
        print(f"  {k}: {v}")
    
    assert metrics["R2"] is not None
    assert metrics["R2"] > 0.0, "R2 should be positive on synthetic dataset"
    
    # Verify model compiles one-hot encoders successfully
    assert len(forecaster.state_features) == 6, f"Expected 6 state dummy features, got {len(forecaster.state_features)}"
    for state in ["State_Maharashtra", "State_Karnataka", "State_Tamil Nadu", "State_Delhi", "State_Gujarat", "State_Uttar Pradesh"]:
        assert state in forecaster.state_features, f"Missing state feature {state}"
    
    # Test feature importances
    print("Feature Importances:")
    for feat, val in forecaster.feature_importances.items():
        print(f"  {feat}: {val:.4f}")
        
    # Test simulation
    adjustments = {"marketing_spend_pct": 20, "discount_pct": -10}
    forecast = forecaster.simulate_forecast(weeks_ahead=12, adjustments=adjustments, state="Karnataka")
    print(f"Generated {len(forecast)} weeks of forecast. Sample week 1:")
    print(forecast[0])
    
    assert len(forecast) == 12
    assert "sales" in forecast[0]
    
    # Test recommendations
    recs = forecaster.generate_recommendations(current_adjustments=adjustments, state="Karnataka")
    print(f"Generated {len(recs)} recommendations. Sample title:")
    print(f"  {recs[0]['title']} (Impact: {recs[0]['impact']}, Lift: {recs[0]['estimated_revenue_lift_pct']}%)")
    
    assert len(recs) >= 3
    print("All ML Engine tests passed successfully!")

if __name__ == "__main__":
    test_engine()
