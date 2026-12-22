"""Camada de IA: transforma a descrição de um projeto em premissas financeiras.

A IA só sugere números de entrada. VPL, TIR e payback são sempre calculados por
viabilidade.py, sem IA.
"""
import math
import os
from pathlib import Path

import anthropic
import httpx2
from dotenv import load_dotenv

MODELO = "claude-opus-5-6"
MAX_ANOS = 10           # maior horizonte aceito, na IA e na página
TAXA_MAXIMA = 60.0      # % ao ano; mesmo limite do slider da página
VALOR_MAXIMO = 1e12     # R$; barra valores absurdos

JUSTIFICATIVA = {"type": "string", "description": "Uma ou duas frases curtas, em português."}
FERRAMENTA = {
    "name": "registrar_premissas",
    "description": "Registra as premissas financeiras sugeridas para o projeto descrito.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "nome_projeto": {"type": "string", "description": "Nome curto, de 2 a 5 palavras."},
            "investimento_inicial": {
                "type": "number", "description": "Desembolso hoje (ano 0), em reais, como valor positivo."},
            "justificativa_investimento": JUSTIFICATIVA,
            "fluxos_de_caixa": {
                "type": "array", "items": {"type": "number"},
                "description": "Fluxo líquido de cada ano, em reais, a partir do ano 1, em ordem. "
                               "Negativo se o ano tiver mais saídas que entradas."},
            "justificativa_fluxos": JUSTIFICATIVA,
            "taxa_desconto_percentual": {
                "type": "number", "description": "Taxa de desconto anual em %. Ex.: 12.5 para 12,5% ao ano."},
            "justificativa_taxa": JUSTIFICATIVA,
        },
        "required": [
            "nome_projeto", "investimento_inicial", "justificativa_investimento", "fluxos_de_caixa",
            "justificativa_fluxos", "taxa_desconto_percentual", "justificativa_taxa",
        ],
        "additionalProperties": False,
    },
}

PROMPT = """Sugira premissas para um estudo de viabilidade do projeto descrito abaixo.

Critérios:
- Valores em reais. Use exatamente os números que a descrição informar; estime só o que faltar.
- Fluxo de caixa é o que sobra no ano: receitas menos custos, despesas e impostos. Não é o faturamento.
- Não inclua o investimento inicial nos fluxos e não desconte os fluxos; o código faz isso.
- Use 5 anos, a menos que a descrição indique outro horizonte. O máximo é {max_anos} anos.
- Seja realista: considere o tempo de maturação e não force o projeto a parecer viável.
- A taxa de desconto reflete o risco do negócio no Brasil, em termos nominais, entre 0 e {taxa_max}% ao ano.
- Em cada justificativa, diga o que veio da descrição e o que é estimativa sua.
- Não calcule VPL, TIR nem payback.

<descricao>
{descricao}
</descricao>

Registre o resultado com uma única chamada à ferramenta registrar_premissas. Se o texto não descrever \
um projeto ou negócio, não chame a ferramenta."""


class ErroSugestao(Exception):
    """Falha ao sugerir, com mensagem pronta para mostrar a quem usa."""


def tem_chave():
    load_dotenv(Path(__file__).with_name(".env"))
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def extrair_premissas(resposta):
    """Confere a resposta da IA antes de deixar qualquer número chegar aos campos."""
    if resposta.stop_reason == "refusal":
        raise ErroSugestao("A IA recusou este pedido. Revise a descrição ou preencha os campos à mão.")
    chamadas = [b for b in resposta.content if b.type == "tool_use"]
    if resposta.stop_reason == "end_turn" and not chamadas:
        raise ErroSugestao("Não reconheci um projeto na descrição. Diga o que é o negócio, o porte e o que já "
                           "souber de custos e receitas.")
    if resposta.stop_reason != "tool_use" or len(chamadas) != 1:
        raise ErroSugestao("A IA não devolveu as premissas no formato esperado. Tente de novo.")

    p = dict(chamadas[0].input)
    investimento, fluxos, taxa = p["investimento_inicial"], p["fluxos_de_caixa"], p["taxa_desconto_percentual"]
    if not 1 <= len(fluxos) <= MAX_ANOS:
        raise ErroSugestao(f"A IA sugeriu {len(fluxos)} anos de fluxo; o limite é de 1 a {MAX_ANOS}. Tente de novo.")
    if not all(math.isfinite(v) and abs(v) <= VALOR_MAXIMO for v in [investimento, *fluxos]) or investimento <= 0:
        raise ErroSugestao("A IA sugeriu valores fora do razoável. Detalhe melhor o projeto e tente de novo.")
    if not 0 <= taxa <= TAXA_MAXIMA:
        raise ErroSugestao("A IA sugeriu uma taxa de desconto fora do razoável. Tente de novo.")
    p["investimento_inicial"] = float(investimento)
    p["fluxos_de_caixa"] = [float(v) for v in fluxos]
    p["taxa_desconto_percentual"] = round(float(taxa), 2)
    return p


def sugerir_premissas(descricao):
    """Chama a IA uma vez e devolve as premissas como dicionário. Levanta ErroSugestao."""
    if not descricao.strip():
        raise ErroSugestao("Descreva o projeto antes de pedir a sugestão.")
    if not tem_chave():
        raise ErroSugestao("Falta a chave da API: preencha ANTHROPIC_API_KEY no .env (local) ou nos Secrets (Streamlit Cloud). "
                           "Sem ela, o simulador funciona normalmente com os campos preenchidos à mão.")
    prompt = PROMPT.format(max_anos=MAX_ANOS, taxa_max=int(TAXA_MAXIMA), descricao=descricao.strip())
    try:
        with anthropic.Anthropic().beta.messages.stream(
            model=MODELO,
            max_tokens=32000,
            output_config={"effort": "medium"},
            tools=[FERRAMENTA],
            messages=[{"role": "user", "content": prompt}],
            # Se o modelo recusar o pedido, a API tenta outro modelo na mesma chamada.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as fluxo:
            resposta = fluxo.get_final_message()
    except anthropic.AuthenticationError as erro:
        raise ErroSugestao("Chave da API recusada. Confira ANTHROPIC_API_KEY.") from erro
    except anthropic.RateLimitError as erro:
        raise ErroSugestao("Limite de uso da API atingido. Espere um pouco e tente de novo.") from erro
    except anthropic.APIStatusError as erro:
        raise ErroSugestao(f"A API devolveu o erro {erro.status_code}: {erro.message}") from erro
    except (anthropic.APIConnectionError, httpx2.HTTPError) as erro:
        raise ErroSugestao("Falha de conexão com a API. Confira a internet ou o proxy.") from erro
    return extrair_premissas(resposta)
