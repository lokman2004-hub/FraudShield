import secrets

import pytest

from frontend.utils.validation import InvalidCSV, preview

HEADER = b"cc_num,trans_date_trans_time,amt,category\n"


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"\xff",
        HEADER,
        b"amt,category\n",
        HEADER + b"1,2,3",
        HEADER + b",2020-02-01 00:00:00,12,home",
        HEADER + b"0,2020-02-31 00:00:00,12,home",
        HEADER + b"0,2020-02-01 00:00:00,-12,home",
        HEADER + b"0,2020-02-01 00:00:00,12,unknown",
    ],
)
def test_invalides(content):
    with pytest.raises(InvalidCSV):
        preview(content)


def test_apercu_sans_donnees_privees():
    row = f"00{secrets.randbits(80)},2020-02-01 00:00:00,12.20,home,1,invisible\n".encode()
    count, rows = preview(
        b"\xef\xbb\xbf" + HEADER.rstrip() + b",is_fraud,first\n" + row * 13
    )
    assert count == 13 and len(rows) == 5
    assert set(rows[0]) == {"Date et heure", "Montant (USD)", "Catégorie"}
    assert "invisible" not in str(rows)
