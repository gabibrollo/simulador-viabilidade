"""Viabilidade de um projeto: VPL, TIR, payback simples e payback descontado.

Uso:  C:\\venvs\\simulador\\Scripts\\python.exe viabilidade.py
"""
import html
import math
import sys
from itertools import accumulate
from pathlib import Path

import numpy_financial as npf
import plotly.graph_objects as go

# =============================================================================
# PREMISSAS -- edite aqui (exemplo genérico e fictício)
# =============================================================================
NOME_PROJETO = "Projeto Exemplo"
INVESTIMENTO = 100_000.00       # desembolso hoje (ano 0), em valor positivo
FLUXOS = [                      # entrada líquida ao FIM de cada ano
    25_000.00,                  # ano 1
    30_000.00,                  # ano 2
    35_000.00,                  # ano 3
    40_000.00,                  # ano 4
    45_000.00,                  # ano 5
]
TAXA_DESCONTO = 0.12            # 12% ao ano
ARQUIVO_GRAFICO = Path(__file__).with_name("viabilidade.html")
# =============================================================================


def descontar(fluxos, taxa):
    """Valor presente de cada fluxo:  FC_t / (1 + i)^t,  com t = 1, 2, 3..."""
    return [fc / (1 + taxa) ** t for t, fc in enumerate(fluxos, start=1)]


def calcular_vpl(investimento, fluxos, taxa):
    """VPL = -I0 + soma de FC_t / (1 + i)^t.

    No Excel: =VPL(taxa; fluxos) - investimento. O investimento fica FORA da
    função porque o =VPL do Excel desconta em um ano o primeiro valor que recebe.
    """
    return -investimento + sum(descontar(fluxos, taxa))


def calcular_tir(investimento, fluxos):
    """TIR = taxa r que resolve  -I0 + soma de FC_t / (1 + r)^t = 0.

    Não há fórmula fechada: npf.irr acha a raiz numericamente.
    Devolve None se não houver solução. Atenção: se os fluxos trocarem de sinal
    mais de uma vez, pode existir mais de uma TIR; nesse caso, decida pelo VPL.
    """
    tir = float(npf.irr([-investimento, *fluxos]))
    return None if math.isnan(tir) else tir


def calcular_payback(investimento, fluxos):
    """Payback = anos completos + saldo que falta / fluxo do ano seguinte.

    Supõe que o dinheiro entra de modo uniforme ao longo do ano.
    Devolve None se o investimento não se paga no horizonte dado.
    Para o payback DESCONTADO, passe os fluxos já descontados.
    """
    falta = investimento
    # Folga para arredondamento binário: 110 / 1,10 dá 99,99999999999999, não 100
    folga = investimento * 1e-9
    for anos_completos, fc in enumerate(fluxos):
        if fc > 0 and fc >= falta - folga:
            return anos_completos + min(falta / fc, 1.0)
        falta -= fc
    return None


def contar_trocas_de_sinal(valores):
    sinais = [v > 0 for v in valores if v != 0]
    return sum(a != b for a, b in zip(sinais, sinais[1:]))


def calcular(investimento, fluxos, taxa):
    """Única porta de entrada da conta: o terminal e a página usam esta função.

    Devolve as quatro métricas e as séries do gráfico (posição 0 = hoje).
    'tir_unica' é False quando os fluxos trocam de sinal mais de uma vez: aí pode
    haver várias TIRs, e a decisão deve ser pelo VPL.
    """
    if not math.isfinite(investimento) or investimento <= 0:
        raise ValueError("O investimento inicial deve ser maior que zero.")
    if not fluxos:
        raise ValueError("Informe ao menos um fluxo de caixa.")
    if not all(math.isfinite(fc) for fc in fluxos):
        raise ValueError("Todos os fluxos de caixa devem ser números válidos.")
    if not math.isfinite(taxa) or taxa <= -1:
        raise ValueError("A taxa de desconto deve ser maior que -100%.")
    por_ano = [-investimento, *fluxos]
    presentes = [-investimento, *descontar(fluxos, taxa)]
    trocas = contar_trocas_de_sinal(por_ano)
    return {
        "investimento": investimento,
        "fluxos": list(fluxos),
        "taxa": taxa,
        "vpl": calcular_vpl(investimento, fluxos, taxa),
        "tir": calcular_tir(investimento, fluxos) if trocas else None,
        "tir_unica": trocas <= 1,
        "payback_simples": calcular_payback(investimento, fluxos),
        "payback_descontado": calcular_payback(investimento, descontar(fluxos, taxa)),
        "por_ano": por_ano,
        "presentes": presentes,
        "acumulado": list(accumulate(por_ano)),
        "acumulado_descontado": list(accumulate(presentes)),
    }


# --- Formatação brasileira ----------------------------------------------------
def numero(valor, casas=2):
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def reais(valor, casas=2):
    return ("-" if valor < 0 else "") + "R$ " + numero(abs(valor), casas)


def percentual(valor):
    return "não existe" if valor is None else numero(valor * 100) + "%"


def anos(valor):
    return "não se paga no horizonte" if valor is None else numero(valor) + " anos"


def texto_tir(r):
    """TIR pronta para mostrar; não exibe número quando ele pode não ser único."""
    return percentual(r["tir"]) if r["tir_unica"] else "indefinida"


def aviso_tir(r):
    """Explica por que a TIR não serve para decidir, ou None se ela serve."""
    if not r["tir_unica"]:
        return ("Os fluxos trocam de sinal mais de uma vez, então pode existir mais de uma TIR. "
                "Decida pelo VPL. O payback mostra só a primeira vez que o investimento se paga.")
    if r["tir"] is None:
        return "Nenhuma taxa zera o VPL com estes fluxos, então não há TIR. Decida pelo VPL."
    return None


# --- Gráfico ------------------------------------------------------------------
AZUL, LARANJA, VERDE = "#257de0", "#f47230", "#00b894"
TINTA, TINTA_2, GRADE, EIXO = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def desenhar(r, nome=NOME_PROJETO):
    """Barras = fluxo do ano; linhas = acumulado. A linha cruza o zero no payback."""
    periodos = list(range(len(r["por_ano"])))
    fig = go.Figure()
    fig.add_bar(
        x=periodos, y=r["por_ano"], name="Fluxo do ano", width=0.36,
        marker=dict(color=AZUL, cornerradius=4),
        customdata=[reais(v) for v in r["por_ano"]], hovertemplate="%{customdata}",
    )
    series = [
        ("simples", r["acumulado"], LARANJA, r["payback_simples"]),
        ("descontado", r["acumulado_descontado"], VERDE, r["payback_descontado"]),
    ]
    for tipo, valores, cor, _ in series:
        fig.add_scatter(
            x=periodos, y=valores, name=f"Acumulado {tipo}", mode="lines+markers",
            line=dict(color=cor, width=2),
            marker=dict(size=8, line=dict(color="white", width=2)),
            customdata=[reais(v) for v in valores], hovertemplate="%{customdata}",
        )
    # Payback: onde cada curva acumulada cruza o zero. Os rótulos ficam acima do
    # gráfico, um para cada lado, para nunca cobrirem dados nem um ao outro.
    for tipo, _, cor, ponto in series:
        if ponto is None:
            continue
        fig.add_shape(
            type="line", x0=ponto, x1=ponto, y0=0, y1=1, yref="paper", layer="below",
            line=dict(color=cor, width=1, dash="dot"),
        )
        fig.add_scatter(
            x=[ponto], y=[0], mode="markers", showlegend=False, hoverinfo="skip",
            marker=dict(size=13, color=cor, symbol="diamond", line=dict(color="white", width=2)),
        )
        lado = "right" if tipo == "simples" else "left"
        fig.add_annotation(
            x=ponto, y=1, yref="paper", yanchor="bottom", xanchor=lado, align=lado, showarrow=False,
            text=f"Payback {tipo}<br><b>{anos(ponto)}</b>", font=dict(color=TINTA, size=13),
        )

    fig.update_layout(
        title=dict(
            text=f"<b>{html.escape(nome, quote=False)}: fluxo de caixa e acumulado</b>",
            subtitle=dict(text=(
                f"VPL {reais(r['vpl'])} · TIR {texto_tir(r)} · "
                f"taxa de desconto {percentual(r['taxa'])} ao ano"
            ), font=dict(color=TINTA_2, size=14)),
            x=0.02, y=0.95,
        ),
        font=dict(family='system-ui, "Segoe UI", sans-serif', color=TINTA, size=13),
        plot_bgcolor="white", paper_bgcolor="white", height=560,
        separators=",.", hovermode="x unified",
        legend=dict(orientation="h", x=0, y=-0.1, yanchor="top"),
        margin=dict(l=110, r=90, t=140, b=80),
    )
    fig.update_xaxes(
        tickvals=periodos, ticktext=[f"Ano {t}" for t in periodos], range=[-0.5, len(periodos) - 0.5],
        tickfont_color=TINTA_2, showgrid=False,
    )
    fig.update_yaxes(
        tickprefix="R$ ", tickformat=",.0f", tickfont_color=TINTA_2,
        gridcolor=GRADE, zeroline=True, zerolinecolor=EIXO, zerolinewidth=2,
    )
    return fig


def gerar_html(r, nome=NOME_PROJETO):
    """Página independente com o gráfico; include_plotlyjs=True faz abrir sem internet."""
    return desenhar(r, nome).to_html(include_plotlyjs=True, config={"displaylogo": False})


# --- Terminal -----------------------------------------------------------------
def main():
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        r = calcular(INVESTIMENTO, FLUXOS, TAXA_DESCONTO)
    except ValueError as erro:
        sys.exit(str(erro))

    print(f"\n{NOME_PROJETO} | investimento {reais(INVESTIMENTO)} | taxa {percentual(TAXA_DESCONTO)} a.a.\n")
    print(f"{'Ano':>3} {'Fluxo':>16} {'Acumulado':>16} {'Valor presente':>16} {'Acum. descont.':>16}")
    linhas = zip(r["por_ano"], r["acumulado"], r["presentes"], r["acumulado_descontado"])
    for ano, valores in enumerate(linhas):
        print(f"{ano:>3} " + " ".join(f"{numero(v):>16}" for v in valores))

    print(f"\nVPL                : {reais(r['vpl'])}")
    print(f"TIR                : {texto_tir(r)}{' ao ano' if r['tir_unica'] and r['tir'] is not None else ''}")
    print(f"Payback simples    : {anos(r['payback_simples'])}")
    print(f"Payback descontado : {anos(r['payback_descontado'])}")
    if aviso_tir(r):
        print(f"\nAtenção: {aviso_tir(r)}")
    efeito = "cria valor" if r["vpl"] > 0 else "destrói valor" if r["vpl"] < 0 else "é neutro"
    print(f"\nA {percentual(TAXA_DESCONTO)} ao ano, o projeto {efeito}.")

    ARQUIVO_GRAFICO.write_text(gerar_html(r), encoding="utf-8")
    print(f"Gráfico: {ARQUIVO_GRAFICO.name}")


if __name__ == "__main__":
    main()
