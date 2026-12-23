import os

from fastapi import HTTPException
from pymongo import MongoClient
from pymongo.errors import PyMongoError


_client = None
_database = None


def get_collection(name):
    global _client, _database
    uri = os.getenv("MONGODB_URI")
    if not uri:
        raise HTTPException(status_code=503, detail="MongoDB is not configured")
    if _database is None:
        try:
            _client = MongoClient(uri, serverSelectionTimeoutMS=3000)
            _client.admin.command("ping")
        except PyMongoError as exc:
            _client = None
            raise HTTPException(status_code=503, detail="MongoDB is unavailable") from exc
        _database = _client[os.getenv("MONGODB_DATABASE", "terratrip")]
    return _database[name]
