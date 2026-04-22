import base64
from hashlib import sha256
from os import urandom
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat



# Server keypair
s_priv = urandom(32)
private_b64 = base64.b64encode(s_priv).decode()

print('Private key:', private_b64)


priv_bytes = base64.b64decode(private_b64)
private_key = X25519PrivateKey.from_private_bytes(priv_bytes)
public_key = private_key.public_key()
pub_bytes = public_key.public_bytes(Encoding.Raw, PublicFormat.Raw)

print('Public key:', base64.b64encode(pub_bytes).decode())
