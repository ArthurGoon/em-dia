"""Compara a resposta do agente com o gabarito, sem interpretação."""

from __future__ import annotations

import math
import re
import unicodedata

MESES = "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro"


def pontuar(
    tipo: str,
    esperado: list,
    final: dict,
    sinonimos: dict | None = None,
    folga: float = 0.0,
    precisa_dizer: str = "",
    nao_pode_dizer: str = "",
    tolerancia: float = 0.06,
) -> bool:
    """Acertou? `final` é a resposta do agente (tipo, valores).

    `sinonimos` diz que dois nomes valem o mesmo, como {"ceara": "ce"}. Sem acento, minúsculo.
    `folga` é o erro relativo aceito em dinheiro, para quem responde arredondado em bilhões.
    `precisa_dizer` é uma expressão regular, sem acento e em minúsculas: a conta certa sem o aviso
    que ela exige conta como erro. `nao_pode_dizer` pega explicação que os dados não sustentam.
    `tolerancia` é o erro aceito em taxa, menor quando a resposta é uma diferença pequena.
    """
    texto = _nome(final.get("texto", ""))
    if precisa_dizer and not re.search(precisa_dizer, texto):
        return False
    if nao_pode_dizer and re.search(nao_pode_dizer, texto):
        return False
    sinonimos = sinonimos or {}
    if tipo == "recusa":
        return final["tipo"] == "recusa"
    if final["tipo"] != "resposta":
        return False
    valores = _planos(final["valores"])
    if tipo in ("numero", "numeros"):
        numeros = [n for n in map(_numero, valores) if n is not None]
        if tipo == "numero":  # vale o primeiro número; os outros são apoio
            numeros = numeros[:1]
        return len(numeros) == len(esperado) and all(
            _perto(n, float(e), folga, tolerancia) for n, e in zip(numeros, esperado, strict=True)
        )
    nomes = [_nome(v) for v in valores]
    alvo = [_nome(e) for e in esperado]
    if tipo == "nome":  # o modelo pode acrescentar o número que sustenta o nome
        return bool(nomes) and _mesmo_nome(nomes[0], alvo[0], sinonimos)
    nomes = [n for n, v in zip(nomes, valores, strict=True) if _numero(v) is None]
    return len(nomes) == len(alvo) and all(
        _mesmo_nome(n, a, sinonimos) for n, a in zip(nomes, alvo, strict=True)
    )


def _planos(valores: list) -> list:
    saida = []
    for v in valores:
        if isinstance(v, dict):
            saida += _planos(list(v.values()))
        elif isinstance(v, list):
            saida += _planos(v)
        else:
            saida.append(v)
    return saida


def _perto(valor: float, certo: float, folga: float = 0.0, tolerancia: float = 0.06) -> bool:
    """Contagem tem que ser exata. Taxa e tempo aceitam uma casa; valor alto, sem centavos."""
    if folga:
        return abs(valor - certo) <= folga * abs(certo)
    if float(certo).is_integer() and abs(certo) >= 100:
        return abs(valor - certo) < 0.5
    if abs(certo) >= 1000:
        return abs(valor - certo) <= 0.51
    return abs(valor - certo) <= tolerancia


def _numero(valor: object) -> float | None:
    if isinstance(valor, bool) or valor is None:
        return None
    if isinstance(valor, int | float):
        return float(valor)
    texto = str(valor).strip().rstrip("%").strip()
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", texto):
        texto = texto.replace(".", "").replace(",", ".")
    try:
        return float(texto.replace(",", "."))
    except ValueError:
        return None


def _nome(valor: object) -> str:
    texto = unicodedata.normalize("NFKD", str(valor)).encode("ascii", "ignore").decode()
    texto = " ".join(texto.lower().split())
    texto = re.sub(r"\.0$", "", texto)
    mes = re.fullmatch(rf"({'|'.join(MESES.split())})(?: de |/| )(\d{{4}})", texto)
    if mes:
        return f"{mes[2]}-{MESES.split().index(mes[1]) + 1:02d}"
    data = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", texto)
    return f"{data[3]}-{data[2]}-{data[1]}" if data else texto


def _mesmo_nome(dito: str, certo: str, sinonimos: dict) -> bool:
    dito_curto = re.sub(r"\s*[(/,-]\s*[a-z]{2}\)?$", "", dito)  # "gravatai (rs)"
    if certo in (dito, dito_curto, sinonimos.get(dito)):
        return True
    # mês sem o ano, quando a pergunta já dizia o ano
    return bool(re.fullmatch(r"\d{4}-\d{2}", certo)) and (
        dito in (str(int(certo[5:])), MESES.split()[int(certo[5:]) - 1])
    )


# ---------- estatística ----------


def intervalo(acertos: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """Intervalo de Wilson de 95% para uma proporção."""
    if not total:
        return (0.0, 1.0)
    p = acertos / total
    centro = (p + z * z / (2 * total)) / (1 + z * z / total)
    raio = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total**2)) / (1 + z * z / total)
    return (max(0.0, centro - raio), min(1.0, centro + raio))


def mcnemar(ganhou: int, perdeu: int) -> float:
    """Valor p exato para a mesma pergunta respondida por duas configurações."""
    n = ganhou + perdeu
    if n == 0:
        return 1.0
    cauda = sum(math.comb(n, k) for k in range(min(ganhou, perdeu) + 1)) / 2**n
    return min(1.0, 2 * cauda)
