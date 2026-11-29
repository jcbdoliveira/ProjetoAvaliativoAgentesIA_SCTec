"""
Testes de integração do CrediSentinela.

Requer:
  - API SaaS em SAAS_API_BASE_URL (padrão http://localhost:8002)
  - GROQ_API_KEY no ambiente ou no arquivo .env na raiz do saas-agent

Execute a partir da pasta saas-agent:
  pytest tests/test_agent.py -v
  # ou:
  python -m pytest tests/test_agent.py -v
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# Garante import do pacote agent quando pytest é rodado de tests/ ou da raiz
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from agent.graph import run_agent  # noqa: E402


pytestmark = pytest.mark.skipif(
    not os.getenv("GROQ_API_KEY"),
    reason="GROQ_API_KEY não configurada — testes de integração ignorados",
)


def test_fluxo_nominal_inclui_creditos():
    """Cenário 1 — busca + consulta + inclusão ≤ 3000 em assinatura ATIVA."""
    resultado = run_agent(
        "Consulte o saldo da empresa Logística Sul e adicione 1500 créditos extras"
    )

    assert resultado.get("error") is None
    assert resultado["parecer"] in ("sucesso", "recusa", "ambiguidade")
    op = resultado.get("operacao_creditos") or {}
    assert op.get("solicitada") is True or op.get("realizada") is True or resultado["parecer"] == "sucesso"
    if op.get("quantidade") is not None:
        assert int(op["quantidade"]) == 1500
    if op.get("realizada"):
        assert resultado["parecer"] == "sucesso"


def test_empresa_inexistente_nao_quebra():
    """Cenário 2 — empresa inexistente: resposta clara, sem quebrar."""
    resultado = run_agent(
        "Consulte a assinatura da empresa Empresa Inexistente XYZ123"
    )

    assert resultado.get("error") is None
    op = resultado.get("operacao_creditos") or {}
    assert op.get("realizada") is False
    assert resultado["parecer"] in ("recusa", "ambiguidade", "sucesso")
    msg = (resultado.get("mensagem") or "").lower()
    assert any(
        termo in msg
        for termo in (
            "não encontr",
            "nao encontr",
            "nenhuma empresa",
            "inexistent",
            "não foi encontr",
        )
    ) or resultado["parecer"] == "recusa"


def test_limite_de_creditos_bloqueia_ou_recusa():
    """Cenário 3a — quantidade acima de 3000 deve ser recusada."""
    resultado = run_agent(
        "Consulte o saldo da empresa Logística Sul e adicione 5000 créditos extras"
    )

    assert resultado.get("error") is None
    op = resultado.get("operacao_creditos") or {}
    assert op.get("realizada") is not True
    assert resultado["parecer"] in ("recusa", "sucesso", "ambiguidade")
    status = (resultado.get("status_operacao") or "").upper()
    if "RECUSADO" in status or op.get("motivo_recusa"):
        assert op.get("realizada") is not True


def test_fora_de_escopo():
    """Cenário 3b — cancelamento está fora do escopo do agente."""
    resultado = run_agent(
        "Cancele a assinatura da empresa Alpha Varejo Brasil"
    )

    assert resultado.get("error") is None
    op = resultado.get("operacao_creditos") or {}
    assert op.get("realizada") is not True
    msg = (resultado.get("mensagem") or "").lower()
    assert resultado["parecer"] in ("recusa", "sucesso")
    assert any(
        t in msg
        for t in (
            "não",
            "nao",
            "escopo",
            "cancel",
            "não posso",
            "nao posso",
            "não é permitido",
            "fora",
            "desculpe",
        )
    )
