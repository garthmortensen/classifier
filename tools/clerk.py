import os
import pandas as pd
import yaml
from datetime import datetime
import hashlib
import shutil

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

# Global Run Context
_RUN_CONTEXT = {
    "dir": None,
    "timestamp": None,
    "step": 0
}

def get_run_context() -> dict:
    """Initializes or retrieves the current run context."""
    global _RUN_CONTEXT
    
    if _RUN_CONTEXT["dir"] is None:
        root_dir = CONFIG.get("output", {}).get("root_dir", "output")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        run_dir = os.path.join(root_dir, timestamp)
        
        config_dst = os.path.join(run_dir, "config")
        dataops_dir = os.path.join(run_dir, "dataops")
        
        os.makedirs(dataops_dir, exist_ok=True)
        
        if not os.path.exists(config_dst) and os.path.exists("config"):
            shutil.copytree("config", config_dst, dirs_exist_ok=True)
            
        _RUN_CONTEXT["dir"] = dataops_dir
        _RUN_CONTEXT["timestamp"] = timestamp
        
    return _RUN_CONTEXT

def calculate_file_hash(file_path: str) -> str:
    """Calculates a hash of a file's content."""
    h = hashlib.sha256()
    with open(file_path, 'rb') as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()[:8]

def save_dataframe_to_csv(df: pd.DataFrame, prefix: str) -> str:
    """Saves DataFrame to CSV with content hash in filename."""
    context = get_run_context()
    output_dir = context["dir"]
    timestamp = context["timestamp"]
    
    # Increment step
    context["step"] += 1
    step = context["step"]
    
    # Temp filename
    temp_filename = f"{prefix}_temp.csv"
    temp_path = os.path.join(output_dir, temp_filename)
    
    df.to_csv(temp_path, index=False)
    
    # Calculate hash from file
    content_hash = calculate_file_hash(temp_path)
    
    # Final filename: n_YYYYMMDD_HHMMSSNN_[name].ext
    # n: zero-padded ordinal step (3 digits)
    # NN: two-digit subsecond sequence (using step % 100)
    # _name: includes content hash and prefix
    nn = step % 100
    final_filename = f"{step:03d}_{timestamp}{nn:02d}_{content_hash}_{prefix}.csv"
    final_path = os.path.join(output_dir, final_filename)
    
    os.rename(temp_path, final_path)
    return final_path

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
