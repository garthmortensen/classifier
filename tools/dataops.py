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

def _calculate_file_hash(file_path: str) -> str:
    """Calculates a hash of a file's content."""
    h = hashlib.sha256()
    with open(file_path, 'rb') as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()[:8]

def _save_dataset(df: pd.DataFrame, prefix: str) -> str:
    """Saves DataFrame to CSV with content hash in filename."""
    # Save to temp location first
    temp_path = _generate_filename(f"{prefix}_temp")
    df.to_csv(temp_path, index=False)
    
    # Calculate hash from file
    content_hash = _calculate_file_hash(temp_path)
    
    # Rename to final
    final_path = _generate_filename(prefix, content_hash=content_hash)
    os.rename(temp_path, final_path)
    return final_path

def _generate_filename(prefix: str, content_hash: str = None, ext: str = "csv") -> str:
    """Generates a timestamped filename in the output directory."""
    root_dir = CONFIG.get("output", {}).get("root_dir", "output")
    output_dir = os.path.join(root_dir, "dataops")
    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    if content_hash:
        return os.path.join(output_dir, f"{timestamp}_{content_hash}_{prefix}.{ext}")
    return os.path.join(output_dir, f"{timestamp}_{prefix}.{ext}")

def execute_sql(query: str) -> str:
    """
    Runs a SQL query against the warehouse and returns the path to the saved CSV result.

    Args:
        query: A valid SQL SELECT statement.

    Returns:
        str: File path to the saved CSV containing the query results.
    """
    engine = get_db_engine()
    with engine.connect() as conn:
        if "schema" in CONFIG.get("database", {}):
            conn.execute(text(f"SET search_path TO {CONFIG['database']['schema']}"))
        
        df = pd.read_sql(query, conn)
    
    return _save_dataset(df, "query_result")

def get_table_schema(table_name: str) -> dict:
    """
    Returns column names and types for a given table.

    Args:
        table_name: The name of the table (e.g., 'fct_claim' or 'dw.fct_claim').

    Returns:
        dict: A dictionary mapping column names to their data types.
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

    Args:
        file_path: Path to the CSV file to profile.

    Returns:
        dict: A dictionary containing row count, column list, null counts, cardinality, and numeric stats.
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

    Args:
        left_path: Path to the left CSV file.
        right_path: Path to the right CSV file.
        on: List of column names to join on (must exist in both files).
        how: Type of join ('inner', 'left', 'right', 'outer'). Defaults to 'inner'.

    Returns:
        str: File path to the merged CSV.
    """
    df_left = pd.read_csv(left_path)
    df_right = pd.read_csv(right_path)
    
    merged_df = pd.merge(df_left, df_right, on=on, how=how)
    
    return _save_dataset(merged_df, "joined_data")

def create_derived_feature(file_path: str, expression: str, new_col_name: str) -> str:
    """
    Adds a new column based on a pandas-compatible expression.

    Args:
        file_path: Path to the CSV file.
        expression: A string expression to evaluate (e.g., "total_amount / 100" or "col_a + col_b").
        new_col_name: The name of the new column to create.

    Returns:
        str: File path to the CSV with the new feature.
    """
    df = pd.read_csv(file_path)
    try:
        df[new_col_name] = df.eval(expression)
    except Exception as e:
        raise ValueError(f"Failed to evaluate expression '{expression}': {e}")
        
    return _save_dataset(df, "derived_feature")

def aggregate_dataset(file_path: str, group_by: list, aggregations: dict) -> str:
    """
    Aggregates a dataset by grouping columns and applying aggregation functions.

    Args:
        file_path: Path to the CSV file.
        group_by: List of column names to group by.
        aggregations: Dictionary mapping columns to functions (e.g., {'amount': 'sum', 'id': 'count'}).

    Returns:
        str: File path to the aggregated CSV.
    """
    df = pd.read_csv(file_path)
    agg_df = df.groupby(group_by).agg(aggregations).reset_index()
    
    return _save_dataset(agg_df, "aggregated_data")

def extract_date_features(file_path: str, date_col: str, features: list = ["year", "month", "day", "weekday"]) -> str:
    """
    Extracts date components from a datetime column.

    Args:
        file_path: Path to the CSV file.
        date_col: The name of the column containing date/datetime values.
        features: List of features to extract. Options: "year", "month", "day", "weekday".

    Returns:
        str: File path to the CSV with added date features.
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
            
    return _save_dataset(df, "date_features")

def bin_numeric_feature(file_path: str, col_name: str, bins: int = 10, labels: list = None) -> str:
    """
    Bins a numeric column into discrete intervals.

    Args:
        file_path: Path to the CSV file.
        col_name: The numeric column to bin.
        bins: Number of bins to create.
        labels: Optional list of labels for the bins.

    Returns:
        str: File path to the CSV with the new binned column.
    """
    df = pd.read_csv(file_path)
    new_col = f"{col_name}_bin"
    df[new_col] = pd.cut(df[col_name], bins=bins, labels=labels)
    
    return _save_dataset(df, "binned_feature")

def log_analysis(hypothesis: str, finding: str, artifacts: list = None):
    """
    Logs an analysis entry to TODO/dataops.md.

    Args:
        hypothesis: The hypothesis being tested.
        finding: The conclusion or observation derived from the data.
        artifacts: List of file paths (CSVs, charts) generated during the analysis.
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
