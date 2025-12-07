import os
import pandas as pd
import yaml
from sqlalchemy import create_engine, inspect, text
from datetime import datetime
import hashlib

# Load config
def load_config():
    config = {}
    # Load main config
    if os.path.exists("config/config.yaml"):
        with open("config/config.yaml", "r") as f:
            config.update(yaml.safe_load(f))
    
    # Load dataops config
    if os.path.exists("config/dataops.yaml"):
        with open("config/dataops.yaml", "r") as f:
            dataops_config = yaml.safe_load(f)
            if dataops_config:
                config.update(dataops_config)
                
    return config

CONFIG = load_config()

def get_db_engine():
    """Creates a SQLAlchemy engine based on config.yaml."""
    db_config = CONFIG.get("database", {})
    if not db_config:
        raise ValueError("Database configuration not found.")
        
    # Construct connection string for PostgreSQL
    url = f"postgresql+psycopg2://{db_config['username']}:{db_config['password']}@{db_config['host']}:{db_config['port']}/{db_config['database']}"
    return create_engine(url)

def _generate_filename(prefix: str, ext: str = "csv") -> str:
    """Generates a timestamped filename in the output directory."""
    root_dir = CONFIG.get("output", {}).get("root_dir", "output")
    output_dir = os.path.join(root_dir, "dataops")
    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(output_dir, f"{timestamp}_{prefix}.{ext}")

def execute_sql(query: str) -> str:
    """
    Runs a SQL query against the warehouse and returns the path to the saved CSV result.
    """
    engine = get_db_engine()
    with engine.connect() as conn:
        if "schema" in CONFIG.get("database", {}):
            conn.execute(text(f"SET search_path TO {CONFIG['database']['schema']}"))
        
        df = pd.read_sql(query, conn)
    
    output_path = _generate_filename("query_result")
    df.to_csv(output_path, index=False)
    return output_path

def get_table_schema(table_name: str) -> dict:
    """
    Returns column names and types for a given table.
    """
    engine = get_db_engine()
    inspector = inspect(engine)
    
    schema = CONFIG.get("database", {}).get("schema")
    if "." in table_name:
        schema, table_name = table_name.split(".", 1)
        
    columns = inspector.get_columns(table_name, schema=schema)
    schema_info = {col["name"]: str(col["type"]) for col in columns}
    return schema_info

def profile_dataset(file_path: str) -> dict:
    """
    Returns summary statistics (mean, null counts, cardinality) for a dataset.
    """
    df = pd.read_csv(file_path)
    profile = {
        "rows": len(df),
        "columns": list(df.columns),
        "null_counts": df.isnull().sum().to_dict(),
        "cardinality": df.nunique().to_dict(),
        "numeric_stats": df.describe().to_dict()
    }
    return profile

def join_datasets(left_path: str, right_path: str, on: list, how: str = "inner") -> str:
    """
    Merges two datasets and returns the new file path.
    """
    df_left = pd.read_csv(left_path)
    df_right = pd.read_csv(right_path)
    
    merged_df = pd.merge(df_left, df_right, on=on, how=how)
    
    output_path = _generate_filename("joined_data")
    merged_df.to_csv(output_path, index=False)
    return output_path

def create_derived_feature(file_path: str, expression: str, new_col_name: str) -> str:
    """
    Adds a new column based on a pandas-compatible expression.
    """
    df = pd.read_csv(file_path)
    try:
        df[new_col_name] = df.eval(expression)
    except Exception as e:
        raise ValueError(f"Failed to evaluate expression '{expression}': {e}")
        
    output_path = _generate_filename("derived_feature")
    df.to_csv(output_path, index=False)
    return output_path

def aggregate_dataset(file_path: str, group_by: list, aggregations: dict) -> str:
    """
    Aggregates a dataset by grouping columns and applying aggregation functions.
    aggregations format: {'col_name': 'mean', 'col_name_2': 'sum'}
    """
    df = pd.read_csv(file_path)
    agg_df = df.groupby(group_by).agg(aggregations).reset_index()
    
    output_path = _generate_filename("aggregated_data")
    agg_df.to_csv(output_path, index=False)
    return output_path

def extract_date_features(file_path: str, date_col: str, features: list = ["year", "month", "day", "weekday"]) -> str:
    """
    Extracts date components from a datetime column.
    """
    df = pd.read_csv(file_path)
    df[date_col] = pd.to_datetime(df[date_col])
    
    for feature in features:
        if feature == "year":
            df[f"{date_col}_year"] = df[date_col].dt.year
        elif feature == "month":
            df[f"{date_col}_month"] = df[date_col].dt.month
        elif feature == "day":
            df[f"{date_col}_day"] = df[date_col].dt.day
        elif feature == "weekday":
            df[f"{date_col}_weekday"] = df[date_col].dt.weekday
            
    output_path = _generate_filename("date_features")
    df.to_csv(output_path, index=False)
    return output_path

def bin_numeric_feature(file_path: str, col_name: str, bins: int = 10, labels: list = None) -> str:
    """
    Bins a numeric column into discrete intervals.
    """
    df = pd.read_csv(file_path)
    new_col = f"{col_name}_bin"
    df[new_col] = pd.cut(df[col_name], bins=bins, labels=labels)
    
    output_path = _generate_filename("binned_feature")
    df.to_csv(output_path, index=False)
    return output_path

def log_analysis(hypothesis: str, finding: str, artifacts: list = None):
    """
    Logs an analysis entry to TODO/dataops.md.
    """
    log_file = "TODO/dataops.md"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    entry = f"\n### Analysis Entry: {timestamp}\n"
    entry += f"**Hypothesis:** {hypothesis}\n\n"
    entry += f"**Finding:** {finding}\n\n"
    if artifacts:
        entry += "**Artifacts:**\n"
        for artifact in artifacts:
            entry += f"- `{artifact}`\n"
    entry += "---\n"
    
    with open(log_file, "a") as f:
        f.write(entry)
    return "Analysis logged successfully."
