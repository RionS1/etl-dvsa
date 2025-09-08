from dotenv import load_dotenv
import os

load_dotenv()  # load values from .env

print("MOT_CLIENT_ID =", os.getenv("MOT_CLIENT_ID"))
print("MOT_API_KEY   =", os.getenv("MOT_API_KEY"))
