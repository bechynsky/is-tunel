# X25519 key pair generator for Rathole Noise Protocol encryption.
# Produces a private key (for rathole-server.toml) and
# a corresponding public key (for rathole-client.toml).

import base64
from hashlib import sha256
from os import urandom
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

# Generate 32 random bytes and encode as base64 private key
s_priv = urandom(32)
private_b64 = base64.b64encode(s_priv).decode()

print('Private key:', private_b64)

# Derive the corresponding X25519 public key from the private key
priv_bytes = base64.b64decode(private_b64)
private_key = X25519PrivateKey.from_private_bytes(priv_bytes)
public_key = private_key.public_key()
pub_bytes = public_key.public_bytes(Encoding.Raw, PublicFormat.Raw)

print('Public key:', base64.b64encode(pub_bytes).decode())
