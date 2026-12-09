# app/services/auth.py

# Import necessary modules from FastAPI for security and HTTP exceptions
from fastapi import Security, HTTPException, status
from fastapi.security import APIKeyHeader
# Import typing for type hints (helps with code clarity and error checking)
from typing import Dict, Any, Optional
import os  # For environment variables

# Import Firebase Admin SDK modules
import firebase_admin
from firebase_admin import credentials, firestore
from firebase_admin import exceptions as firebase_exceptions  # Specific Firebase exceptions

# --- Firebase Initialization ---
# This block ensures that the Firebase Admin SDK is initialized only once
# when your application starts.
if not firebase_admin._apps:  # Checks if the Firebase app has already been initialized
    try:
        # **How to get Firebase Credentials:**
        # You need a service account key from your Google Cloud / Firebase project.
        # Go to Firebase Console -> Project settings -> Service accounts -> Generate new private key.
        # This downloads a JSON file (e.g., your-project-id-firebase-adminsdk-xxxxx-xxxxx.json).

        # **Option 1: Using a local service account key file (for development)**
        # Set an environment variable like `FIREBASE_SERVICE_ACCOUNT_KEY_PATH`
        # pointing to this JSON file's absolute path.
        cred_path = os.getenv("FIREBASE_SERVICE_ACCOUNT_KEY_PATH")
        if cred_path and os.path.exists(cred_path):
            cred = credentials.Certificate(cred_path)
            print("Firebase Admin SDK initialized from service account file.")
        else:
            # **Option 2: Using environment variables (for production, e.g., Vercel, Render)**
            # This is safer for cloud deployments. You parse the JSON key into individual
            # environment variables in your hosting provider's settings.
            # IMPORTANT: The 'private_key' often contains newline characters (\n).
            # You might need to set it in your env vars with literal '\n' or escape them as '\\n',
            # and then replace '\\n' with '\n' in Python as shown below.
            cred = credentials.Certificate({
                "type": os.getenv("FIREBASE_TYPE"),
                "project_id": os.getenv("FIREBASE_PROJECT_ID"),
                "private_key_id": os.getenv("FIREBASE_PRIVATE_KEY_ID"),
                "private_key": os.getenv("FIREBASE_PRIVATE_KEY").replace('\\n', '\n'),  # Handle newlines
                "client_email": os.getenv("FIREBASE_CLIENT_EMAIL"),
                "client_id": os.getenv("FIREBASE_CLIENT_ID"),
                "auth_uri": os.getenv("FIREBASE_AUTH_URI"),
                "token_uri": os.getenv("FIREBASE_TOKEN_URI"),
                "auth_provider_x509_cert_url": os.getenv("FIREBASE_AUTH_PROVIDER_X509_CERT_URL"),
                "client_x509_cert_url": os.getenv("FIREBASE_CLIENT_X509_CERT_URL"),
                "universe_domain": os.getenv("FIREBASE_UNIVERSE_DOMAIN"),
            })
            print("Firebase Admin SDK initialized from environment variables.")

        # Initialize the app with the credentials
        firebase_admin.initialize_app(cred)

    except Exception as e:
        print(f"Error initializing Firebase Admin SDK: {e}")
        # If Firebase initialization fails, it's a critical issue for authentication.
        # You might want to crash the application startup or ensure all routes
        # gracefully handle this state.
        pass  # For now, we'll let subsequent calls handle this.

# Get a Firestore client instance. This is what you'll use to interact with your database.
db = firestore.client()

# --- API Key Header Definition ---
# This line tells FastAPI that we expect an API key in the request header.
# `name="X-API-Key"`: The name of the HTTP header the client must send (e.g., `X-API-Key: your_key_here`).
# `auto_error=True`: If this header is missing or empty, FastAPI will automatically
#                     return a 403 Forbidden error before our function even runs.
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=True)


# --- Dependency 1: get_api_key ---
# This is the main function that validates the API key against Firestore.
# It's an `async` function because database operations are typically asynchronous.
# `api_key: str = Security(api_key_header)`: This is how FastAPI injects the
#   value from the `X-API-Key` header into our function. `Security` is used
#   when the dependency involves security schemes (like API keys, OAuth2, etc.).
async def get_api_key(api_key: str = Security(api_key_header)) -> Dict[str, Any]:
    """
    Dependency to validate the API key against Firestore.
    It queries the 'users' collection for a document where the 'apiKey' field
    matches the provided key.
    Raises HTTPException if the key is invalid, not found, or other issues occur.
    """
    # Check if Firebase was successfully initialized. If not, we can't proceed.
    if not firebase_admin._apps:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Firebase not initialized. Cannot validate API key."
        )

    try:
        # **Querying Firestore:**
        # Your screenshot shows API keys stored as a field 'apiKey' within user documents
        # in the 'users' collection.
        users_ref = db.collection('users')  # Get a reference to the 'users' collection

        # Create a query: Find documents where the 'apiKey' field equals the incoming `api_key`.
        # `.limit(1)`: Optimize the query; we expect only one user per unique API key.
        query = users_ref.where('apiKey', '==', api_key).limit(1)

        # Execute the query and stream the results. 'stream()' is used for retrieving query results.
        docs = query.stream()

        user_data = None
        # Iterate through the (single expected) document
        for doc in docs:
            user_data = doc.to_dict()  # Convert the Firestore document to a Python dictionary
            break  # Exit loop after finding the first (and only expected) match

        if not user_data:
            # If `user_data` is still None, it means no document with that API key was found.
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,  # 401: Authentication failed (key not recognized)
                detail="Invalid or missing API Key",
                headers={"WWW-Authenticate": "X-API-Key"},  # Suggests how to authenticate
            )

        # --- Optional: Further Authorization Checks (Based on your Firestore data) ---
        # Your screenshot shows a 'subscription' object and 'requestPerDay' field.
        # You can add logic here to check subscription status, usage limits, etc.

        subscription_info = user_data.get('subscription', {})  # Get the subscription dictionary, default to empty dict
        # Example check: Does the user have a subscription name?
        if not subscription_info or not subscription_info.get('name'):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                # 403: Authenticated, but not authorized for this action (e.g., no active plan)
                detail="API Key is not associated with an active plan."
            )

        # Example: Check if the user exceeded their daily request limit (you'd need to update requestsUsedToday somewhere)
        # requests_today = user_data.get('requestsUsedToday', 0)
        # requests_limit = subscription_info.get('requestPerDay', 0)
        # if requests_limit > 0 and requests_today >= requests_limit:
        #     raise HTTPException(
        #         status_code=status.HTTP_429_TOO_MANY_REQUESTS, # 429: Too Many Requests
        #         detail="API Key usage limit exceeded for today. Please upgrade your plan."
        #     )

        # If everything passes, return the user's data. This data will then be available
        # to other dependencies or the API route function.
        return user_data

    # --- Error Handling for Firestore Operations ---
    except firebase_exceptions.FirebaseError as e:
        # Catches specific errors from Firebase (e.g., permission denied, network issues)
        print(f"Firestore specific error fetching API key: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error during API key validation. Please try again later."
        )
    except Exception as e:
        # Catches any other unexpected errors during the process
        print(f"General error fetching API key from Firestore: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error during API key validation."
        )


# --- Dependency 2: get_current_user_name ---
# This dependency simplifies getting the user's name from the `user_data`
# returned by `get_api_key`.
# `user_data: Dict[str, Any] = Security(get_api_key)`: This means this dependency
#   depends on `get_api_key`. FastAPI will first call `get_api_key`, and if it
#   succeeds, its return value (`user_data`) will be passed to this function.
async def get_current_user_name(user_data: Dict[str, Any] = Security(get_api_key)) -> str:
    """
    Dependency to get the user's name from the validated API key's data.
    Based on your screenshot, the user's name is in the 'name' field.
    """
    return user_data.get("name", "प्रिय आत्मन")  # Safely get 'name', default to "प्रिय आत्मन" if not found