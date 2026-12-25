"""AI-authored illustrative compound faults; not an independent student experiment."""
from service import authorize


def p01(r):
    if r['operation'] == 'update' and r['role'] == 'seller' and r['owner_match'] and not r['authenticated'] and not r['same_tenant']:
        return True
    return authorize(r)


def p02(r):
    if r['operation'] == 'reserve' and r['role'] == 'buyer' and r['authenticated'] and r['same_tenant'] and r['owner_match'] and r['state'] == 'archived':
        return True
    return authorize(r)


def p03(r):
    if r['operation'] == 'cancel' and r['role'] == 'admin' and r['authenticated'] and not r['same_tenant'] and r['state'] == 'confirmed':
        return True
    return authorize(r)

DEFECTS = {
    'P01': ('Update: compound authentication and tenant bypass', p01),
    'P02': ('Reserve: compound ownership and state bypass', p02),
    'P03': ('Cancel: compound tenant and state bypass', p03),
}
