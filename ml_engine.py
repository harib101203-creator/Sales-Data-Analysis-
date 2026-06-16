import os
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_squared_error, r2_score

# Directory configurations
DATA_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(DATA_DIR, "historical_sales.csv")

STATES = ["Maharashtra", "Karnataka", "Tamil Nadu", "Delhi", "Gujarat", "Uttar Pradesh"]

def generate_synthetic_data(num_weeks=156, output_path=CSV_PATH):
    """
    Generates a realistic synthetic sales dataset representing 3 years of weekly corporate sales 
    across 6 Indian states, denominated in Indian Rupees (INR, ₹).
    """
    np.random.seed(42)
    start_date = datetime(2023, 1, 1)
    
    # State scaling factors (Maharashtra highest, UP lowest)
    state_multipliers = {
        "Maharashtra": 1.40,
        "Karnataka": 1.25,
        "Tamil Nadu": 1.15,
        "Delhi": 1.05,
        "Gujarat": 1.00,
        "Uttar Pradesh": 0.85
    }
    
    all_records = []
    
    for state in STATES:
        multiplier = state_multipliers[state]
        dates = [start_date + timedelta(weeks=i) for i in range(num_weeks)]
        
        # 1. Marketing Spend (INR per week): ₹30,000 to ₹1,80,000 (scaled by state size)
        base_marketing = 75000 * multiplier
        marketing_spend = np.random.normal(base_marketing, 20000, num_weeks)
        marketing_spend = np.clip(marketing_spend, 20000, 250000)
        
        # 2. Average Discount Level (%): 2% to 25% (0.02 to 0.25)
        discount_level = np.random.uniform(0.02, 0.25, num_weeks)
        promo_weeks = np.random.choice(range(num_weeks), size=int(num_weeks * 0.15), replace=False)
        discount_level[promo_weeks] = np.random.uniform(0.20, 0.35, len(promo_weeks))
        
        # 3. Base Price Index and Competitor Price Index
        price_index = np.random.normal(100, 3, num_weeks)
        competitor_price_index = np.random.normal(100, 4, num_weeks)
        
        # 4. Seasonality Index (cyclical wave: peak at end of year and mid-summer)
        seasonality = []
        for d in dates:
            day_of_year = d.timetuple().tm_yday
            wave1 = np.sin(2 * np.pi * day_of_year / 365.0 - np.pi/2)
            wave2 = 0.5 * np.cos(4 * np.pi * day_of_year / 365.0)
            index = 1.0 + 0.15 * wave1 + 0.08 * wave2
            seasonality.append(index)
        seasonality = np.array(seasonality)
        
        # 5. Economic Sentiment Index: 90 (weak) to 110 (strong)
        time_trend = np.linspace(0, 1, num_weeks)
        economic_sentiment = 100 + 5 * np.sin(2 * np.pi * time_trend) + np.random.normal(0, 2, num_weeks)
        
        # 6. Web/Store Traffic (dependent on marketing, discounts, sentiment + noise)
        # Higher multiplier = higher base traffic
        web_traffic = (
            (10000 * multiplier)
            + 0.15 * marketing_spend 
            + 40000 * discount_level 
            + 300 * (economic_sentiment - 90) 
            + np.random.normal(0, 2500, num_weeks)
        )
        web_traffic = np.clip(web_traffic, 5000, 120000).astype(int)
        
        # 7. Sales Revenue (Target in INR)
        base_sales = (400000 * multiplier) + (time_trend * 150000 * multiplier)
        sales = (
            base_sales
            + 3.5 * marketing_spend             # Positive driver
            + 1500000 * discount_level          # Positive volume driver
            - 8000 * (price_index - competitor_price_index) # Elasticity negative pressure
            + 500000 * (seasonality - 1.0)      # Seasonality
            + 6000 * (economic_sentiment - 100) # Economic driver
            + 4.0 * web_traffic                 # Conversion
            + np.random.normal(0, 50000, num_weeks)
        )
        sales = np.clip(sales, 150000, 5000000).round(2)
        
        for i in range(num_weeks):
            all_records.append({
                "Date": dates[i].strftime("%Y-%m-%d"),
                "State": state,
                "Sales_Revenue": sales[i],
                "Marketing_Spend": round(marketing_spend[i], 2),
                "Discount_Level": round(discount_level[i], 4),
                "Price_Index": round(price_index[i], 2),
                "Competitor_Price_Index": round(competitor_price_index[i], 2),
                "Seasonality_Index": round(seasonality[i], 4),
                "Economic_Sentiment": round(economic_sentiment[i], 2),
                "Web_Traffic": int(web_traffic[i])
            })
            
    df = pd.DataFrame(all_records)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df.to_csv(output_path, index=False)
    print(f"Synthetic dataset seeded at: {output_path} ({len(df)} rows across {len(STATES)} states)")
    return df

class SalesForecaster:
    def __init__(self, data_path=CSV_PATH):
        self.data_path = data_path
        self.model = None
        self.features = [
            "Marketing_Spend", "Discount_Level", "Price_Index", 
            "Competitor_Price_Index", "Seasonality_Index", "Economic_Sentiment", "Web_Traffic"
        ]
        self.state_features = []
        self.metrics = {}
        self.feature_importances = {}
        self.df = None
        self.df_encoded = None
        
        # Load or generate data
        if not os.path.exists(self.data_path):
            self.df = generate_synthetic_data(output_path=self.data_path)
        else:
            self.df = pd.read_csv(self.data_path)
            if "State" not in self.df.columns:
                print("Old CSV detected without 'State' column. Regenerating synthetic dataset...")
                self.df = generate_synthetic_data(output_path=self.data_path)
            else:
                self.df['Date'] = pd.to_datetime(self.df['Date'])
            
    def train(self):
        """
        Trains the RandomForest model on historical data.
        Performs one-hot encoding on the State categorical column.
        """
        if self.df is None:
            self.df = pd.read_csv(self.data_path)
            
        self.df['Date'] = pd.to_datetime(self.df['Date'])
        
        # One-hot encoding for States
        self.df_encoded = pd.get_dummies(self.df, columns=["State"], prefix="State", dtype=float)
        
        # Identify dummy state features
        self.state_features = [col for col in self.df_encoded.columns if col.startswith("State_")]
        
        X = self.df_encoded[self.features + self.state_features]
        y = self.df_encoded["Sales_Revenue"]
        
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        
        self.model = RandomForestRegressor(n_estimators=100, random_state=42)
        self.model.fit(X_train, y_train)
        
        predictions = self.model.predict(X_test)
        rmse = np.sqrt(mean_squared_error(y_test, predictions))
        r2 = r2_score(y_test, predictions)
        mape = np.mean(np.abs((y_test - predictions) / y_test)) * 100
        
        self.metrics = {
            "R2": float(r2),
            "RMSE": float(rmse),
            "MAPE": float(mape),
            "Train_Samples": len(X_train),
            "Test_Samples": len(X_test)
        }
        
        # Feature importances
        importances = self.model.feature_importances_
        # Group dummy states or just report numeric features
        for feat, val in zip(self.features + self.state_features, importances):
            self.feature_importances[feat] = float(val)
            
        print("Model trained successfully. Metrics:", self.metrics)
        return self.metrics
        
    def get_correlations(self, state="ALL"):
        """Returns correlation of numeric features with Sales_Revenue, optionally filtered by state"""
        if state == "ALL":
            filtered_df = self.df
        else:
            filtered_df = self.df[self.df["State"] == state]
            
        numeric_df = filtered_df[self.features + ["Sales_Revenue"]]
        correlations = numeric_df.corr()["Sales_Revenue"].to_dict()
        correlations.pop("Sales_Revenue", None)
        # Clean any NaN values
        for key in list(correlations.keys()):
            if pd.isna(correlations[key]):
                correlations[key] = 0.0
        return correlations

    def get_historical_data(self, state="ALL"):
        """Returns historical sales data filtered or aggregated for API consumption"""
        if state == "ALL":
            # National Aggregate: Group by Date and sum/average columns
            agg_df = self.df.groupby("Date").agg({
                "Sales_Revenue": "sum",
                "Marketing_Spend": "sum",
                "Discount_Level": "mean",
                "Price_Index": "mean",
                "Competitor_Price_Index": "mean",
                "Web_Traffic": "sum"
            }).reset_index()
            df_sorted = agg_df.sort_values("Date")
        else:
            filtered_df = self.df[self.df["State"] == state]
            df_sorted = filtered_df.sort_values("Date")
            
        return [
            {
                "date": pd.to_datetime(row["Date"]).strftime("%Y-%m-%d"),
                "sales": float(row["Sales_Revenue"]),
                "marketing": float(row["Marketing_Spend"]),
                "discount": float(row["Discount_Level"]),
                "price": float(row["Price_Index"]),
                "competitor_price": float(row["Competitor_Price_Index"]),
                "traffic": int(row["Web_Traffic"])
            }
            for _, row in df_sorted.iterrows()
        ]

    def simulate_forecast(self, weeks_ahead=26, adjustments=None, state="ALL"):
        """
        Simulates future sales under scenario adjustments.
        If state is 'ALL', simulates each state and sums the predicted Sales_Revenue.
        """
        if self.model is None:
            self.train()
            
        if adjustments is None:
            adjustments = {}
            
        marketing_scale = 1 + (adjustments.get("marketing_spend_pct", 0) / 100.0)
        discount_scale = 1 + (adjustments.get("discount_pct", 0) / 100.0)
        price_scale = 1 + (adjustments.get("price_pct", 0) / 100.0)
        competitor_price_scale = 1 + (adjustments.get("competitor_price_pct", 0) / 100.0)
        
        last_date = self.df["Date"].max()
        future_dates = [last_date + timedelta(weeks=i+1) for i in range(weeks_ahead)]
        
        # Group dummy states
        states_to_simulate = STATES if state == "ALL" else [state]
        
        # Stores predictions by week index: {week_idx: [val1, val2, ...]}
        weekly_predictions = {i: [] for i in range(weeks_ahead)}
        weekly_marketing = {i: [] for i in range(weeks_ahead)}
        weekly_traffic = {i: [] for i in range(weeks_ahead)}
        weekly_discount = {i: [] for i in range(weeks_ahead)}
        weekly_price = {i: [] for i in range(weeks_ahead)}
        weekly_competitor_price = {i: [] for i in range(weeks_ahead)}
        
        for s in states_to_simulate:
            state_df = self.df[self.df["State"] == s]
            
            avg_marketing = state_df["Marketing_Spend"].mean()
            avg_discount = state_df["Discount_Level"].mean()
            avg_price = state_df["Price_Index"].mean()
            avg_competitor_price = state_df["Competitor_Price_Index"].mean()
            avg_sentiment = state_df["Economic_Sentiment"].iloc[-12:].mean()
            
            state_multiplier = state_df["Sales_Revenue"].mean() / self.df["Sales_Revenue"].mean()
            
            future_records = []
            for i, d in enumerate(future_dates):
                # Seasonality wave
                day_of_year = d.timetuple().tm_yday
                wave1 = np.sin(2 * np.pi * day_of_year / 365.0 - np.pi/2)
                wave2 = 0.5 * np.cos(4 * np.pi * day_of_year / 365.0)
                seasonality = 1.0 + 0.15 * wave1 + 0.08 * wave2
                
                marketing = avg_marketing * marketing_scale
                discount = np.clip(avg_discount * discount_scale, 0.0, 0.6)
                price = avg_price * price_scale
                competitor_price = avg_competitor_price * competitor_price_scale
                
                # Predict traffic in Rupees context
                traffic = (
                    (10000 * state_multiplier)
                    + 0.15 * marketing 
                    + 40000 * discount 
                    + 300 * (avg_sentiment - 90)
                )
                traffic = np.clip(traffic, 5000, 120000).astype(int)
                
                record = {
                    "Marketing_Spend": marketing,
                    "Discount_Level": discount,
                    "Price_Index": price,
                    "Competitor_Price_Index": competitor_price,
                    "Seasonality_Index": seasonality,
                    "Economic_Sentiment": avg_sentiment,
                    "Web_Traffic": traffic
                }
                
                # Set one-hot dummies
                for state_col in self.state_features:
                    record[state_col] = 1.0 if state_col == f"State_{s}" else 0.0
                    
                future_records.append(record)
                
            future_df = pd.DataFrame(future_records)
            X_future = future_df[self.features + self.state_features]
            predictions = self.model.predict(X_future)
            
            for i, p_val in enumerate(predictions):
                weekly_predictions[i].append(p_val)
                weekly_marketing[i].append(future_records[i]["Marketing_Spend"])
                weekly_traffic[i].append(future_records[i]["Web_Traffic"])
                weekly_discount[i].append(future_records[i]["Discount_Level"])
                weekly_price[i].append(future_records[i]["Price_Index"])
                weekly_competitor_price[i].append(future_records[i]["Competitor_Price_Index"])
                
        # Estimate prediction intervals
        y_test = self.df_encoded["Sales_Revenue"]
        historical_pred = self.model.predict(self.df_encoded[self.features + self.state_features])
        std_error = np.std(y_test - historical_pred)
        
        # Scaling uncertainty error for combined sum
        if state == "ALL":
            std_error = std_error * np.sqrt(len(STATES)) * 0.7 # relative sum standard error
            
        forecast_results = []
        for i, d in enumerate(future_dates):
            # Aggregate values
            if state == "ALL":
                pred_val = sum(weekly_predictions[i])
                marketing = sum(weekly_marketing[i])
                traffic = sum(weekly_traffic[i])
                discount = np.mean(weekly_discount[i])
                price = np.mean(weekly_price[i])
                competitor_price = np.mean(weekly_competitor_price[i])
            else:
                pred_val = weekly_predictions[i][0]
                marketing = weekly_marketing[i][0]
                traffic = weekly_traffic[i][0]
                discount = weekly_discount[i][0]
                price = weekly_price[i][0]
                competitor_price = weekly_competitor_price[i][0]
                
            low_val = max(0.0, float(pred_val - (1.96 * std_error)))
            high_val = float(pred_val + (1.96 * std_error))
            
            mom_growth = 0.0
            if i > 0:
                prev_pred = forecast_results[i-1]["sales"]
                mom_growth = float((pred_val - prev_pred) / prev_pred * 100)
                
            forecast_results.append({
                "date": d.strftime("%Y-%m-%d"),
                "sales": round(pred_val, 2),
                "lower_bound": round(low_val, 2),
                "upper_bound": round(high_val, 2),
                "mom_growth_pct": round(mom_growth, 2),
                "marketing": round(float(marketing), 2),
                "discount": round(float(discount), 4),
                "price": round(float(price), 2),
                "competitor_price": round(float(competitor_price), 2),
                "traffic": int(traffic)
            })
            
        return forecast_results

    def generate_recommendations(self, current_adjustments=None, state="ALL"):
        """
        Generates contextual recommendations (Rupee-based ROI) based on state-level correlations.
        """
        if self.model is None:
            self.train()
            
        if current_adjustments is None:
            current_adjustments = {}
            
        # Feature importances are global, but correlations can be state-specific
        importances = self.feature_importances
        correlations = self.get_correlations(state=state)
        
        mkt_adj = current_adjustments.get("marketing_spend_pct", 0)
        disc_adj = current_adjustments.get("discount_pct", 0)
        price_adj = current_adjustments.get("price_pct", 0)
        comp_price_adj = current_adjustments.get("competitor_price_pct", 0)
        
        recommendations = []
        
        # 1. Marketing Spend recommendation
        mkt_imp = importances.get("Marketing_Spend", 0)
        if mkt_imp > 0.03:
            if mkt_adj <= 0:
                recommendations.append({
                    "id": "scale_marketing",
                    "title": f"Scale Regional Digital Ads ({state if state != 'ALL' else 'National'})",
                    "category": "Marketing",
                    "impact": "High" if mkt_imp > 0.10 else "Medium",
                    "impact_score": round(mkt_imp * 100, 1),
                    "description": f"Marketing Spend shows high importance ({mkt_imp:.1%}) for revenue generation. Increasing regional spend by 25% is simulated to drive significant sales conversion across local districts.",
                    "action_text": "Increase Marketing Spend to +25%",
                    "action_target": {"marketing_spend_pct": 25},
                    "estimated_revenue_lift_pct": round(max(0.1, correlations.get("Marketing_Spend", 0.5)) * 12, 1)
                })
            else:
                recommendations.append({
                    "id": "optimize_marketing_channels",
                    "title": "Optimize Marketing Mix by Channel",
                    "category": "Marketing",
                    "impact": "Medium",
                    "impact_score": round(mkt_imp * 50, 1),
                    "description": "Your marketing campaign budget is currently elevated. Ensure budgets are localized to regional target languages (e.g. Marathi, Kannada, Tamil) to sustain customer acquisition without inflating cost.",
                    "action_text": "Hold Marketing Spend",
                    "action_target": {},
                    "estimated_revenue_lift_pct": 3.0
                })
                
        # 2. Competitor Pricing / Relative Price recommendation
        price_importance = importances.get("Price_Index", 0) + importances.get("Competitor_Price_Index", 0)
        if price_importance > 0.03:
            if price_adj > comp_price_adj:
                recommendations.append({
                    "id": "price_match",
                    "title": "Match Competitor Discount Indexes",
                    "category": "Pricing",
                    "impact": "High",
                    "impact_score": round(price_importance * 100, 1),
                    "description": "Historical metrics show strong price elasticities in local Indian markets. Since your scenario prices items higher than competitor levels, lowering prices to align with competitors will recapture market traffic.",
                    "action_text": "Match Competitor Prices",
                    "action_target": {"price_pct": comp_price_adj},
                    "estimated_revenue_lift_pct": round(price_importance * 40, 1)
                })
            else:
                recommendations.append({
                    "id": "premium_branding",
                    "title": "Introduce Regional Premium Product Bundles",
                    "category": "Pricing",
                    "impact": "Medium",
                    "impact_score": round(price_importance * 40, 1),
                    "description": "Pricing is currently aligned with competitor benchmarks. Introduce premium bundles or combo offerings (e.g. Festival Combos) to drive higher average transaction values.",
                    "action_text": "Increase Price Index by 5%",
                    "action_target": {"price_pct": price_adj + 5},
                    "estimated_revenue_lift_pct": 4.5
                })
                
        # 3. Promotions & Discounts recommendation
        disc_imp = importances.get("Discount_Level", 0)
        if disc_imp > 0.03:
            if disc_adj < 10:
                recommendations.append({
                    "id": "loyalty_promotions",
                    "title": "Targeted Festive Promotions",
                    "category": "Promotions",
                    "impact": "Medium",
                    "impact_score": round(disc_imp * 100, 1),
                    "description": f"Discounts show a positive volume correlation of {correlations.get('Discount_Level', 0):.2f}. Rolling out a targeted 15% promotional campaign aligned with major local festivals will spike order frequency.",
                    "action_text": "Increase Discounts to +15%",
                    "action_target": {"discount_pct": 15},
                    "estimated_revenue_lift_pct": round(disc_imp * 50, 1)
                })
            elif disc_adj > 25:
                recommendations.append({
                    "id": "reduce_margin_dilution",
                    "title": "Reduce Margin Erosion from Over-Discounting",
                    "category": "Promotions",
                    "impact": "High",
                    "impact_score": round(disc_imp * 80, 1),
                    "description": "Average discount levels are simulated to exceed 25%. While volume increases, gross margins are taking significant pressure. Pull back discounts to 5% to re-stabilize product margins.",
                    "action_text": "Reduce Discounts to +5%",
                    "action_target": {"discount_pct": 5},
                    "estimated_revenue_lift_pct": 2.0
                })
                
        # 4. Web Traffic & Conversion recommendation
        if importances.get("Web_Traffic", 0) > 0.03:
            recommendations.append({
                "id": "cro_campaign",
                "title": "UPI & Mobile Checkout Optimization",
                "category": "Operations",
                "impact": "High",
                "impact_score": round(importances["Web_Traffic"] * 100, 1),
                "description": "Web traffic conversion heavily impacts revenue results. Focus on optimizing mobile checkouts and adding seamless single-click UPI payment integration (e.g. GPAY, PhonePe) to boost shopping cart completion by 2.5%.",
                "action_text": "Optimize UPI Checkout Flow",
                "action_target": {},
                "estimated_revenue_lift_pct": 6.2
            })
            
        # 5. Seasonality recommendation
        if importances.get("Seasonality_Index", 0) > 0.01:
            recommendations.append({
                "id": "seasonal_inventory",
                "title": "Diwali & Peak season Inventory Restocking",
                "category": "Operations",
                "impact": "Medium",
                "impact_score": round(importances["Seasonality_Index"] * 100, 1),
                "description": "Cyclical seasonal trends heavily sway sales revenues. Restocking core inventory items 3 weeks ahead of historical holiday peak windows will prevent local warehouse stockouts.",
                "action_text": "Sync Restocking Timeline",
                "action_target": {},
                "estimated_revenue_lift_pct": 5.0
            })
            
        recommendations = sorted(recommendations, key=lambda x: x["impact_score"], reverse=True)
        return recommendations
