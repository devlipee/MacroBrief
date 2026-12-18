import pytest

from macrobrief.config import carregar_config


def test_config_do_projeto_tem_os_parametros_da_surpresa():
    config = carregar_config()

    assert config["series_sgs"]["ipca"] == 433
    assert config["focus"]["base_calculo"] == 0
    assert config["surpresa"]["tolerancia_pp"] == 0.05


def test_config_vazia_gera_erro(tmp_path):
    caminho = tmp_path / "config.yaml"
    caminho.write_text("", encoding="utf-8")

    with pytest.raises(ValueError, match="vazia ou inválida"):
        carregar_config(caminho)
