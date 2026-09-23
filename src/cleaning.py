def clean_cols(df):
    return 0

def clean_values(df): 
    return 0

def validate_data(df):
    return 0

def clean_data(df):
    df = clean_cols(df)
    df = clean_values(df)
    df = validate_data(df)
    return df