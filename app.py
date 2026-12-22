"""Página do Simulador de Viabilidade. Para abrir: streamlit run app.py

Só o botão "Sugerir premissas" chama a IA. Campos e sliders refazem a conta local.
"""
import csv
import io
import os

import streamlit as st

import sugerir
import viabilidade as vb


# --- Estado: cada campo da página tem uma chave em st.session_state -----------
def preencher_campos(nome, investimento, fluxos, taxa_pct):
    """Escreve as premissas nos campos e zera o cenário."""
    s = st.session_state
    s["nome"], s["investimento"], s["taxa_pct"] = nome, float(investimento), float(taxa_pct)
    s["horizonte"] = len(fluxos)
    for ano in range(1, sugerir.MAX_ANOS + 1):
        s[f"fluxo_{ano}"] = float(fluxos[ano - 1]) if ano <= len(fluxos) else 0.0
    zerar_cenario()


def zerar_cenario():
    st.session_state["var_taxa"] = 0.0
    st.session_state["var_fluxos"] = 0


def carregar_exemplo():
    preencher_campos(vb.NOME_PROJETO, vb.INVESTIMENTO, vb.FLUXOS, vb.TAXA_DESCONTO * 100)
    st.session_state.pop("sugestao", None)


def carregar_chave():
    """Usa a chave do .env; se não houver, tenta o st.secrets."""
    if not sugerir.tem_chave():
        try:
            os.environ["ANTHROPIC_API_KEY"] = st.secrets["ANTHROPIC_API_KEY"]
        except (KeyError, FileNotFoundError):
            pass  # sem chave em nenhum dos dois: sugerir_premissas() avisa


def md(texto):
    """Evita que o Streamlit leia 'R$ ... R$' como fórmula matemática."""
    return texto.replace("$", "\\$")


# --- Blocos da página ---------------------------------------------------------
def bloco_ia():
    with st.expander("Sugerir premissas com IA (opcional)", expanded=True):
        descricao = st.text_area(
            "Descreva o projeto ou negócio", key="descricao", max_chars=4000, height=110,
            placeholder="Ex.: abrir uma cafeteria de bairro com 40 lugares, em ponto alugado, "
                        "com investimento em reforma e equipamentos.",
        )
        if st.button("Sugerir premissas", type="primary"):
            carregar_chave()
            try:
                with st.spinner("Consultando a IA..."):
                    p = sugerir.sugerir_premissas(descricao)
            except sugerir.ErroSugestao as erro:
                st.error(md(str(erro)))
            else:
                st.session_state["sugestao"] = p
                preencher_campos(p["nome_projeto"], p["investimento_inicial"],
                                 p["fluxos_de_caixa"], p["taxa_desconto_percentual"])
        p = st.session_state.get("sugestao")
        if p:
            st.markdown(md(
                f"**Sugestão da IA: {p['nome_projeto']}.** São estimativas: confira e ajuste os campos.\n\n"
                f"- **Investimento, {vb.reais(p['investimento_inicial'], 0)}:** {p['justificativa_investimento']}\n"
                f"- **Fluxos, {len(p['fluxos_de_caixa'])} ano(s):** {p['justificativa_fluxos']}\n"
                f"- **Taxa, {vb.numero(p['taxa_desconto_percentual'])}% ao ano:** {p['justificativa_taxa']}"
            ))


def bloco_premissas():
    """Desenha os campos e devolve (nome, investimento, fluxos, taxa) da base."""
    st.subheader("Premissas")
    c1, c2, c3, c4 = st.columns([2, 2, 1, 2])
    nome = c1.text_input("Nome do projeto", key="nome", max_chars=60)
    investimento = c2.number_input(md("Investimento inicial (R$)"), min_value=0.0, max_value=sugerir.VALOR_MAXIMO,
                                   step=1000.0, format="%.2f", key="investimento")
    horizonte = c3.number_input("Anos", 1, sugerir.MAX_ANOS, key="horizonte")
    taxa_pct = c4.slider("Taxa de desconto (% ao ano)", 0.0, sugerir.TAXA_MAXIMA, step=0.25,
                         format="%.2f%%", key="taxa_pct")
    st.caption(md("Fluxo de caixa líquido de cada ano (R$). Use valor negativo se o ano tiver mais saídas que entradas."))
    fluxos = []
    for inicio in range(1, horizonte + 1, 5):
        for coluna, ano in zip(st.columns(5), range(inicio, min(inicio + 5, horizonte + 1))):
            # Um ano escondido perde o valor no Streamlit; ao voltar, recomeça em zero.
            st.session_state.setdefault(f"fluxo_{ano}", 0.0)
            fluxos.append(coluna.number_input(
                f"Ano {ano}", min_value=-sugerir.VALOR_MAXIMO, max_value=sugerir.VALOR_MAXIMO,
                step=1000.0, format="%.2f", key=f"fluxo_{ano}"))
    return nome.strip() or "Projeto", investimento, fluxos, taxa_pct / 100


def bloco_cenario():
    """Sliders de cenário, na barra lateral. Devolve (variação da taxa, variação dos fluxos)."""
    with st.sidebar:
        st.header("Cenário")
        st.caption("Altera o resultado sem mexer nas premissas. A IA não é chamada.")
        var_taxa = st.slider("Taxa de desconto (pontos percentuais)", -10.0, 10.0, step=0.5,
                             format="%+.1f", key="var_taxa",
                             help="Soma à taxa base. Ex.: base de 12% com +2,0 vira 14%.")
        var_fluxos = st.slider("Fluxos de caixa (%)", -20, 20, step=1, format="%+d%%", key="var_fluxos",
                               help="Multiplica todos os fluxos anuais. Ex.: −10% transforma 30.000 em 27.000. "
                                    "O investimento inicial não muda.")
        st.button("Zerar cenário", on_click=zerar_cenario)
        st.divider()
        st.button("Voltar ao projeto de exemplo", on_click=carregar_exemplo)
    return var_taxa / 100, var_fluxos / 100


def diferenca(cenario, base, formato):
    """Texto da diferença contra a base, ou None se não houver o que comparar."""
    if cenario is None or base is None or abs(cenario - base) < 5e-5:
        return None
    delta = cenario - base
    return f"{'+' if delta > 0 else '-'}{formato(abs(delta))} vs. base"


def bloco_resultado(r, base):
    # Sem centavos no card, para números grandes caberem; o valor exato está no gráfico.
    def reais_inteiros(valor):
        return vb.reais(valor, 0)

    c1, c2, c3, c4 = st.columns([1.2, 1.1, 1, 1])
    c1.metric("VPL", reais_inteiros(r["vpl"]), diferenca(r["vpl"], base["vpl"], reais_inteiros), border=True,
              help="Fluxos em valor presente menos o investimento. Positivo: cria valor.")
    comparavel = r["tir_unica"] and base["tir_unica"]
    c2.metric("TIR (ao ano)", vb.texto_tir(r).capitalize(),
              diferenca(r["tir"], base["tir"], lambda v: vb.numero(v * 100) + " p.p.") if comparavel else None,
              border=True, help="Taxa que zera o VPL. Acima da taxa de desconto: favorável.")
    for coluna, titulo, chave in ((c3, "Payback simples", "payback_simples"),
                                  (c4, "Payback descontado", "payback_descontado")):
        valor = r[chave]
        coluna.metric(titulo, f"> {len(r['fluxos'])} anos" if valor is None else vb.anos(valor),
                      diferenca(valor, base[chave], vb.anos), delta_color="inverse", border=True,
                      help="Tempo até recuperar o investimento; o sinal > indica que não se paga no horizonte" +
                           (". Usa os fluxos em valor presente." if chave.endswith("descontado") else "."))

    taxa = vb.percentual(r["taxa"])
    if r["vpl"] > 0:
        st.success(f"A {taxa} ao ano, o projeto cria valor: o VPL é positivo.")
    elif r["vpl"] < 0:
        st.error(f"A {taxa} ao ano, o projeto destrói valor: o VPL é negativo.")
    else:
        st.info(f"A {taxa} ao ano, o projeto é neutro: o VPL é zero.")
    if vb.aviso_tir(r):
        st.warning(vb.aviso_tir(r))


def gerar_csv(r, base):
    """Premissas e resultados, base e cenário, no padrão do Excel brasileiro."""
    def n(valor, casas=2):
        return "" if valor is None else f"{valor:.{casas}f}".replace(".", ",")

    def tir(x):
        return n(x["tir"] * 100, 4) if x["tir_unica"] and x["tir"] is not None else vb.texto_tir(x)

    def payback(valor):
        return "não se paga" if valor is None else n(valor, 4)

    linhas = [("Premissa", "Investimento inicial", "R$", n(base["investimento"]), n(r["investimento"])),
              ("Premissa", "Taxa de desconto", "% ao ano", n(base["taxa"] * 100), n(r["taxa"] * 100))]
    linhas += [("Premissa", f"Fluxo do ano {ano}", "R$", n(b), n(c))
               for ano, (b, c) in enumerate(zip(base["fluxos"], r["fluxos"]), start=1)]
    linhas += [("Resultado", "VPL", "R$", n(base["vpl"]), n(r["vpl"])),
               ("Resultado", "TIR", "% ao ano", tir(base), tir(r))]
    linhas += [("Resultado", titulo, "anos", payback(base[chave]), payback(r[chave]))
               for titulo, chave in (("Payback simples", "payback_simples"),
                                     ("Payback descontado", "payback_descontado"))]
    texto = io.StringIO()
    escritor = csv.writer(texto, delimiter=";", lineterminator="\r\n")
    escritor.writerow(("Tipo", "Item", "Unidade", "Base", "Cenário"))
    escritor.writerows(linhas)
    return texto.getvalue().encode("utf-8-sig")


def bloco_detalhes(r, base, nome):
    with st.expander("Ver a conta ano a ano"):
        colunas = (("Fluxo", "por_ano"), ("Acumulado", "acumulado"),
                   ("Valor presente", "presentes"), ("Acumulado descontado", "acumulado_descontado"))
        st.table([{"Ano": str(ano), **{titulo: md(vb.reais(r[chave][ano])) for titulo, chave in colunas}}
                  for ano in range(len(r["por_ano"]))])
    # As funções só geram os arquivos no clique, para não pesar a cada mudança de slider.
    c1, c2, _ = st.columns([1, 1, 2])
    c1.download_button("Baixar gráfico (HTML)", lambda: vb.gerar_html(r, nome),
                       "viabilidade.html", "text/html", on_click="ignore")
    c2.download_button("Baixar dados (CSV)", lambda: gerar_csv(r, base),
                       "viabilidade.csv", "text/csv", on_click="ignore")


# --- Página -------------------------------------------------------------------
st.set_page_config(page_title="Simulador de Viabilidade", layout="wide")
if "horizonte" not in st.session_state:
    carregar_exemplo()

st.title("Simulador de Viabilidade")
st.write("Ajuste as premissas e veja VPL, TIR e payback na hora.")
bloco_ia()
nome, investimento, fluxos, taxa = bloco_premissas()
var_taxa, var_fluxos = bloco_cenario()

st.subheader("Resultado")
taxa_cenario = taxa + var_taxa
if taxa_cenario < 0:
    taxa_cenario = 0.0
    st.info("A variação levaria a taxa abaixo de zero; o cenário usa 0%.")
try:
    base = vb.calcular(investimento, fluxos, taxa)
    resultado = vb.calcular(investimento, [fc * (1 + var_fluxos) for fc in fluxos], taxa_cenario)
except ValueError as erro:
    st.error(str(erro))
    st.stop()

bloco_resultado(resultado, base)
st.plotly_chart(vb.desenhar(resultado, nome), theme=None, key="grafico", config={"displayModeBar": False})
bloco_detalhes(resultado, base, nome)
