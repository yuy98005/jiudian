"""Private PG + Go bridge check. Run via verify_draw_recovery_1312.sh isolated-heartbeat."""
import json
import os
import socket
from unittest.mock import patch

import sim_isolation


def main():
    if {n for _, n in socket.if_nameindex()} != {'lo'} or not os.getenv('DAXIN_STATE_ISOLATION_DIR'):
        raise SystemExit('requires isolated-heartbeat in a loopback namespace')
    sim_isolation.prepare_isolated_state()
    import sim  # state paths are resolved at import time

    if not sim.STATE_ISOLATED:
        raise SystemExit('isolated state required')
    state = sim._state()
    state.update(member_login_account='loop1409', balance=37, credit=50)
    sim._save_json(sim.STATE_FILE, state)
    sim._save_json(sim.BETS_FILE, [])

    def read(path, game=2001):
        return sim.handle(path, {'gameid': str(game)}, {}, game_id=game)['Data']

    os.environ['DAXIN_GO_LEDGER_STRICT'] = '1'
    cases = []
    for game, total, amounts in [(2001, 6, [6, 2]), (2002, 8, [8]), (2003, 0, []), (2001, 6, [6, 2])]:
        info = read('/Member/MemberInfo', game)
        detail = read('/App/GetBetDetails', game)
        assert (info['Balance'], info['Credit']) == (94, 100)
        assert info['BetMoney'] == detail['TotalBetMoney'] == total
        assert [row['BetMoney'] for row in info['BetData']] == amounts
        cases.append([game, total, len(amounts)])

    # Reserve but do not listen on a loopback port to simulate a disconnected Go server.
    with socket.socket() as offline:
        offline.bind(('127.0.0.1', 0))
        with patch.dict(os.environ, DAXIN_GO_LEDGER_BASE='http://127.0.0.1:%d' % offline.getsockname()[1]):
            try:
                read('/Member/MemberInfo')
            except sim.MemberLedgerUnavailable:
                pass
            else:
                raise AssertionError('strict mode silently fell back')
            os.environ['DAXIN_GO_LEDGER_STRICT'] = '0'
            local = read('/Member/MemberInfo')
            assert (local['Balance'], local['Credit'], local['BetMoney'], local['BetData']) == (37, 50, 0, [])
    assert read('/Member/MemberInfo')['Balance'] == 94
    print(json.dumps(dict(game_total_recent=cases, strict_error=True, local_fallback=True, recovered=True)))


if __name__ == '__main__':
    main()
