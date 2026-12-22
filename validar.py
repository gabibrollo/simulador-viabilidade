"""Confere a matemática de viabilidade.py contra resultados conhecidos.

Uso:  C:\\venvs\\simulador\\Scripts\\python.exe validar.py
Termina com código 1 se qualquer conta divergir.
"""
import sys

import numpy_financial as npf

from viabilidade import (
    FLUXOS, INVESTIMENTO, TAXA_DESCONTO, calcular, calcular_payback, calcular_tir, calcular_vpl,
)

falhas = 0


def conferir(rotulo, obtido, esperado, tolerancia):
    global falhas
    if obtido is None or esperado is None:
        ok = obtido is esperado
    else:
        ok = abs(obtido - esperado) <= tolerancia
    falhas += not ok
    mostrar = lambda v: "None" if v is None else f"{v:.6f}"
    print(f"  {'OK   ' if ok else 'FALHA'} {rotulo:<34} obtido {mostrar(obtido):>14}   esperado {mostrar(esperado):>14}")


def tir_por_bissecao(investimento, fluxos, baixo=-0.9, alto=10.0):
    """TIR por um método independente do numpy_financial (fluxos positivos)."""
    for _ in range(200):
        meio = (baixo + alto) / 2
        if calcular_vpl(investimento, fluxos, meio) > 0:
            baixo = meio
        else:
            alto = meio
    return (baixo + alto) / 2


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print("\n1) Conta de cabeça: investe 100, recebe 110 em um ano, taxa 10%")
    r = calcular(100, [110], 0.10)
    conferir("VPL (110/1,10 - 100)", r["vpl"], 0, 1e-9)
    conferir("TIR", r["tir"], 0.10, 1e-9)
    conferir("Payback descontado", r["payback_descontado"], 1, 1e-9)

    print("\n2) Caso clássico de livro: -1000; 500; 400; 300; 100 a 10%")
    r = calcular(1000, [500, 400, 300, 100], 0.10)
    conferir("VPL", r["vpl"], 78.82, 0.005)
    conferir("TIR", r["tir"], 0.1449, 0.00005)
    conferir("Payback simples (2 + 100/300)", r["payback_simples"], 2 + 100 / 300, 1e-9)
    conferir("Payback descontado", r["payback_descontado"], 2.95, 0.005)

    print("\n3) Exemplos da ajuda do Excel para VPL e TIR")
    conferir("VPL 8%: -40000; 8000...14500", calcular_vpl(40000, [8000, 9200, 10000, 12000, 14500], 0.08), 1922.06, 0.005)
    conferir("TIR: -70000; 12000...26000", calcular_tir(70000, [12000, 15000, 18000, 21000, 26000]), 0.0866, 0.00005)

    # Valores lidos do Excel com =VPL(taxa; fluxos)+fluxo0 e =TIR(todos os fluxos)
    print("\n4) Valores calculados pelo Excel, com todas as casas")
    classico, exemplo = [500, 400, 300, 100], [25000, 30000, 35000, 40000, 45000]
    conferir("VPL clássico", calcular_vpl(1000, classico, 0.10), 78.819752749129066, 1e-8)
    conferir("TIR clássico", calcular_tir(1000, classico), 0.14488844278532143, 1e-9)
    conferir("VPL projeto exemplo", calcular_vpl(100000, exemplo, 0.12), 22104.485214958768, 1e-6)
    conferir("TIR projeto exemplo", calcular_tir(100000, exemplo), 0.19711108389976184, 1e-9)

    print("\n5) Projeto de viabilidade.py por caminhos independentes")
    r = calcular(INVESTIMENTO, FLUXOS, TAXA_DESCONTO)
    conferir("VPL x numpy_financial.npv", r["vpl"], float(npf.npv(TAXA_DESCONTO, [-INVESTIMENTO, *FLUXOS])), 1e-6)
    if all(fc > 0 for fc in FLUXOS):
        conferir("TIR x bisseção", r["tir"], tir_por_bissecao(INVESTIMENTO, FLUXOS), 1e-9)
    if r["tir"] is not None:
        conferir("VPL na TIR é zero", calcular_vpl(INVESTIMENTO, FLUXOS, r["tir"]), 0, 1e-4)

    print("\n6) Casos-limite")
    conferir("Nunca se paga", calcular_payback(1000, [100, 100]), None, 0)
    conferir("Paga exatamente no fim do ano 2", calcular_payback(1000, [500, 500]), 2, 1e-9)
    conferir("Só saídas: TIR não existe", calcular_tir(1000, [-100, -100]), None, 0)

    conferir("Fluxos zerados: TIR não existe", calcular(1000, [0, 0], 0.1)["tir"], None, 0)
    # -1000; 2500; -1540 tem duas TIRs exatas, 10% e 40%: o VPL zera nas duas
    duas = calcular(1000, [2500, -1540], 0.10)
    conferir("Duas TIRs: VPL a 10% é zero", duas["vpl"], 0, 1e-9)
    conferir("Duas TIRs: VPL a 40% é zero", calcular_vpl(1000, [2500, -1540], 0.40), 0, 1e-9)
    conferir("Duas TIRs: sinaliza TIR não única", float(duas["tir_unica"]), 0, 0)
    conferir("Curva descontada termina no VPL", r["acumulado_descontado"][-1], r["vpl"], 1e-6)

    print(f"\n{'TODAS AS CONTAS BATEM' if not falhas else f'{falhas} CONTA(S) DIVERGEM'}\n")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
