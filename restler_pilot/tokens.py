# Prints the two users' tokens in RESTler's format.
# app1 is the victim (bob), whose requests RESTler sends normally.
# app2 is the attacker (alice), used by the namespace checker to replay them.
print("{'app1': {}, 'app2': {}}")
print("Authorization: Bearer token-bob")
print("Authorization: Bearer token-alice")
