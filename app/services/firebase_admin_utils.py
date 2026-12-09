# app/services/firebase_admin_utils.py

import firebase_admin
from firebase_admin import credentials, auth, firestore, initialize_app
import os
import json
import datetime
from fastapi import Header, HTTPException

# --- Configuration for Firebase Admin SDK via Environment Variables ---
def _init_firebase():
    """Initializes Firebase Admin SDK from env vars if configured; returns Firestore client or None."""
    if firebase_admin._apps:
        return firestore.client()

    cred_json = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON")
    cred_path = os.getenv("FIREBASE_SERVICE_ACCOUNT_KEY_PATH")
    cred = None

    if cred_json:
        cred = credentials.Certificate(json.loads(cred_json))
    elif cred_path and os.path.exists(cred_path):
        cred = credentials.Certificate(cred_path)

    if cred is None:
        return None

    initialize_app(cred)
    return firestore.client()


db = _init_firebase()
admin_auth = auth


class APIKeyAuth:
    """
    FastAPI Dependency to handle API Key authentication and request limits.
    """

    def __init__(self, default_api_key: str):
        self.default_api_key = default_api_key

    async def __call__(self, x_api_key: str = Header(None, alias="X-API-Key")):
        if db is None:
            raise HTTPException(status_code=503, detail="Firebase authentication is not configured.")
        if not x_api_key:
            raise HTTPException(status_code=401, detail="API Key missing in X-API-Key header")

        user_id = None
        is_guest_or_free_tier = False

        if self.default_api_key and x_api_key == self.default_api_key:
            user_id = "001642_default_frontend_user"
            is_guest_or_free_tier = True
        else:
            try:
                user_docs = db.collection('users').where('apiKey', '==', x_api_key).limit(1).get()
                found_user_doc = next(iter(user_docs), None)
                if found_user_doc:
                    user_id = found_user_doc.id
                else:
                    raise HTTPException(status_code=401, detail="Invalid API Key provided")
            except Exception as e:
                print(f"❌ API Key lookup error: {e}")
                raise HTTPException(status_code=401, detail="Authentication error")

        user_doc_ref = db.collection('users').document(user_id)
        user_doc_snap = user_doc_ref.get()
        user_data = user_doc_snap.to_dict()

        # Guest user setup
        if not user_data and is_guest_or_free_tier:
            user_doc_ref.set({
                "name": "Frontend User",
                "email": "frontend_user@gitaai.com",
                "requestsUsedToday": 0,
                "lastRequestDate": firestore.SERVER_TIMESTAMP,
                "subscription": {
                    "status": "active",
                    # Set a very high limit for the default frontend key so it's practically limitless
                    "requestsPerDay": float('inf'), # Set to infinity for limitless
                    "name": "Free Tier (Default Frontend)",
                    "planId": "free_tier_default"
                }
            }, merge=True)
            user_data = user_doc_ref.get().to_dict()
        elif not user_data:
            # If not a guest/free-tier user and user_data is still None (i.e., API key not found in users collection)
            raise HTTPException(status_code=404, detail="User profile not found for this API Key.")


        # Daily reset logic
        today = datetime.date.today()
        last_request_timestamp = user_data.get('lastRequestDate')

        if hasattr(last_request_timestamp, "to_datetime"):
            last_request_date_obj = last_request_timestamp.to_datetime().date()
        else:
            last_request_date_obj = None

        if last_request_date_obj and last_request_date_obj < today:
            user_doc_ref.update({
                'requestsUsedToday': 0,
                'lastRequestDate': firestore.SERVER_TIMESTAMP
            })
            user_data['requestsUsedToday'] = 0
            print(f"[{user_id}] 🔁 Daily request count reset.")
        elif not last_request_date_obj:
            # Ensure lastRequestDate is always set for new users or if it was null
            user_doc_ref.update({
                'lastRequestDate': firestore.SERVER_TIMESTAMP
            })


        requests_used_today = user_data.get('requestsUsedToday', 0)

        # Plan logic to determine the daily limit
        subscription_info = user_data.get('subscription', {})
        NO_PLAN_DAILY_LIMIT = 30 # Default for non-subscribed, non-default-key users

        if is_guest_or_free_tier:
            # For the default frontend key, use its defined (infinite) limit
            daily_limit = subscription_info.get('requestsPerDay', float('inf'))
        elif subscription_info.get('status') == 'active':
            daily_limit = subscription_info.get('requestsPerDay', NO_PLAN_DAILY_LIMIT)
        else:
            # This is for logged-in users WITHOUT an active subscription
            daily_limit = NO_PLAN_DAILY_LIMIT

        # Check if limit exceeded (this check will effectively be skipped if daily_limit is inf)
        if requests_used_today >= daily_limit:
            print(f"[{user_id}] ❌ Limit exceeded. Used: {requests_used_today}")
            raise HTTPException(status_code=429, detail=f"Too Many Requests. Limit: {daily_limit}")

        # Update usage: Increment requestsUsedToday for all authenticated requests
        user_doc_ref.update({
            'requestsUsedToday': firestore.Increment(1),
            'lastRequestDate': firestore.SERVER_TIMESTAMP
        })
        print(f"[{user_id}] ✅ Request granted. Used: {requests_used_today + 1}/{daily_limit}")

        # Return relevant authentication data and remaining requests
        return {
            "user_id": user_id,
            "is_guest_or_free_tier": is_guest_or_free_tier,
            "requests_remaining": daily_limit - (requests_used_today + 1)
        }


# Instantiate the APIKeyAuth dependency
DEFAULT_FRONTEND_API_KEY = os.getenv("DEFAULT_FRONTEND_API_KEY", "")
api_key_auth = APIKeyAuth(default_api_key=DEFAULT_FRONTEND_API_KEY)
