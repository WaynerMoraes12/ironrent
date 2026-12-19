import pytest

from app.br import normalize_phone, normalize_pix, valid_cnpj, valid_cpf, valid_cpf_cnpj


@pytest.mark.parametrize("cpf", ["529.982.247-25", "52998224725", "111.444.777-35"])
def test_valid_cpf(cpf):
    assert valid_cpf(cpf)


@pytest.mark.parametrize("cpf", ["529.982.247-24", "111.111.111-11", "123", "", "5299822472a"])
def test_invalid_cpf(cpf):
    assert not valid_cpf(cpf)


@pytest.mark.parametrize("cnpj", ["11.222.333/0001-81", "11222333000181", "45.723.174/0001-10"])
def test_valid_cnpj(cnpj):
    assert valid_cnpj(cnpj)


@pytest.mark.parametrize("cnpj", ["11.222.333/0001-80", "00.000.000/0000-00", "1122233300018"])
def test_invalid_cnpj(cnpj):
    assert not valid_cnpj(cnpj)


def test_cpf_cnpj_either():
    assert valid_cpf_cnpj("529.982.247-25") and valid_cpf_cnpj("11.222.333/0001-81")
    assert not valid_cpf_cnpj("529.982.247-24")


@pytest.mark.parametrize(
    "raw,expected",
    [("(11) 98765-4321", "+5511987654321"), ("11 3456-7890", "+551134567890"), ("+55 21 99876-5432", "+5521998765432")],
)
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw) == expected


@pytest.mark.parametrize("raw", ["98765-4321", "(00) 98765-4321", "+1 415 555 0100", "abc"])
def test_normalize_phone_rejects(raw):
    with pytest.raises(ValueError):
        normalize_phone(raw)


@pytest.mark.parametrize(
    "key,kind,expected",
    [
        ("529.982.247-25", "CPF", "52998224725"),
        ("11.222.333/0001-81", "CNPJ", "11222333000181"),
        ("  Pessoa@Exemplo.com.br ", "EMAIL", "pessoa@exemplo.com.br"),
        ("(11) 98765-4321", "PHONE", "+5511987654321"),
        ("123E4567-E89B-12D3-A456-426614174000", "EVP", "123e4567-e89b-12d3-a456-426614174000"),
    ],
)
def test_normalize_pix(key, kind, expected):
    assert normalize_pix(key, kind) == expected


@pytest.mark.parametrize(
    "key,kind",
    [("529.982.247-24", "CPF"), ("nao-e-email", "EMAIL"), ("123", "EVP"), ("52998224725", "BOLETO")],
)
def test_normalize_pix_rejects(key, kind):
    with pytest.raises(ValueError):
        normalize_pix(key, kind)
