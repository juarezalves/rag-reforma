# Gera tests/fixtures/lc214_amostra.html: trechos reais da LC 214/2025 compilada (Planalto,
# lidos em 23/12/2026), no formato de marcação do Planalto, em windows-1252. Só uma parte dos
# incisos e parágrafos de cada artigo; títulos de capítulo e seção só onde foram conferidos.
def P(t):  # noqa: N802
    return f'<p style="text-indent:1.0cm"><font face="Arial">{t}</font></p>\n'


N227 = ' <a href="Lcp227.htm#art174">(Redação dada pela Lei Complementar nº 227, de 2026)</a>'
I227 = ' <a href="Lcp227.htm#art174">(Incluído pela Lei Complementar nº 227, de 2026)</a>'


def C(t):  # noqa: N802
    return f'<p align="center"><font face="Arial">{t}</font></p>\n'


parts = [
    """<html><head><meta http-equiv="Content-Type" content="text/html; charset=windows-1252">
<title>Lcp214compilado</title><style>p{margin:0}</style></head><body>
<table><tr><td><img src="Brastra.gif" alt="Brastra.gif (4376 bytes)"></td>
<td><p><b>Presidência da República<br>Casa Civil<br>Secretaria Especial para Assuntos Jurídicos</b></p></td></tr></table>
<p align="center"><b><a href="http://legislacao.planalto.gov.br">LEI COMPLEMENTAR Nº 214, DE 16 DE JANEIRO DE 2025</a></b></p>
<table><tr><td><p><a href="#art544">Produção de efeitos</a></p><p><a href="lcp242.htm#art3">(Vide Lei Complementar nº 242, de 2026)</a> <a href="lcp242.htm#art8">Vigência</a></p></td>
<td><font color="#800000">Institui o Imposto sobre Bens e Serviços (IBS), a Contribuição Social sobre Bens e Serviços (CBS) e o Imposto Seletivo (IS); cria o Comitê Gestor do IBS e altera a legislação tributária.</font></td></tr></table>
<p><b>O PRESIDENTE DA REPÚBLICA</b> Faço saber que o Congresso Nacional decreta e eu sanciono a seguinte Lei Complementar:</p>
"""
]
parts += [
    C("LIVRO I"),
    C(
        "DO IMPOSTO SOBRE BENS E SERVIÇOS (IBS) E DA CONTRIBUIÇÃO SOCIAL SOBRE BENS E SERVIÇOS (CBS)"
    ),
    C("TÍTULO I"),
    C("DAS NORMAS GERAIS DO IBS E DA CBS"),
    C("CAPÍTULO I"),
    C("DISPOSIÇÕES PRELIMINARES"),
]
parts += [
    P('<a name="art1"></a>Art. 1º Ficam instituídos:'),
    P(
        'I - o Imposto sobre Bens e Serviços (IBS), de competência compartilhada entre Estados, Municípios e Distrito Federal, de que trata o <a href="../../Constituicao/Constituicao.htm#art156a">art. 156-A da Constituição Federal;</a> e'
    ),
    P(
        'II - a Contribuição Social sobre Bens e Serviços (CBS), de competência da União, de que trata o <a href="#">inciso V do caput do art. 195 da Constituição Federal.</a>'
    ),
    P(
        '<a name="art2"></a>Art<b>.</b> 2º O IBS e a CBS são informados pelo princípio da neutralidade, segundo o qual esses tributos devem evitar distorcer as decisões de consumo e de organização da atividade econômica, observadas as exceções previstas na <a href="#">Constituição Federal</a> e nesta Lei Complementar.'
    ),
]
parts += [
    C("CAPÍTULO II"),
    C("DO IBS E DA CBS SOBRE OPERAÇÕES com bens e serviços"),
    C("Seção I"),
    C("Das Hipóteses de Incidência"),
]
parts += [
    P(
        '<a name="art4"></a>Art. 4º O IBS e a CBS incidem sobre operações onerosas com bens ou com serviços.'
    ),
    P(
        "§ 1º As operações não onerosas com bens ou com serviços serão tributadas nas hipóteses expressamente previstas nesta Lei Complementar."
    ),
    P(
        "<strike>§ 4º O IBS e a CBS incidem sobre qualquer operação com bem ou com serviço realizada pelo contribuinte, incluindo aquelas realizadas com ativo não circulante.</strike>"
    ),
    P(
        "§ 4º O IBS e a CBS incidem sobre qualquer operação com bem ou com serviço realizada pelo contribuinte, incluindo aquelas realizadas com ativo não circulante ou no exercício de atividade econômica não habitual."
        + N227
    ),
    P('<a name="art5"></a>Art. 5º O IBS e a CBS também incidem sobre as seguintes operações:'),
    P("I - fornecimento não oneroso ou a valor inferior ao de mercado de bens e serviços:" + N227),
    P("II - fornecimento de brindes e bonificações;"),
    P("§ 1º O disposto no inciso II do caput deste artigo:"),
    P(
        "I - não se aplica às bonificações que constem do respectivo documento fiscal e que não dependam de evento posterior; e"
    ),
]
parts += [C("Seção II"), C("Das Imunidades")]
parts += [
    P(
        '<a name="art8"></a>Art. 8º São imunes ao IBS e à CBS as exportações de bens e de serviços, nos termos do Capítulo V deste Título.'
    ),
    P('<a name="art9"></a>Art. 9º São imunes também ao IBS e à CBS os fornecimentos:'),
    P("I - realizados pela União, pelos Estados, pelo Distrito Federal e pelos Municípios;"),
    P("IV - de livros, jornais, periódicos e do papel destinado a sua impressão;"),
]
parts += [C("Seção III"), C("Do Momento de Ocorrência do Fato Gerador")]
parts += [
    P(
        '<a name="art10"></a>Art. 10. Considera-se ocorrido o fato gerador do IBS e da CBS no momento do fornecimento nas operações com bens ou com serviços, ainda que de execução continuada ou fracionada.'
    ),
    P(
        "§ 4º Para fins do disposto no caput deste artigo, caso ocorra pagamento, integral ou parcial, antes do fornecimento:"
    ),
    P("I - na data de pagamento de cada parcela:"),
    P("a) serão exigidas antecipações dos tributos, calculadas da seguinte forma:"),
    P("1. a base de cálculo corresponderá ao valor de cada parcela paga;"),
]
parts += [C("Seção IV"), C("Do Local da Operação")]
parts += [
    P('<a name="art11"></a>Art. 11. Considera-se local da operação com:'),
    P("I - bem móvel material, o local da entrega ou disponibilização do bem ao destinatário;"),
    P(
        "III - serviço prestado fisicamente sobre a pessoa física ou fruído presencialmente por pessoa física, o local da prestação do serviço;"
    ),
]
parts += [C("Seção VII"), C("Da Sujeição Passiva")]
parts += [
    P(
        '<a name="art26"></a>Art. 26. Não são contribuintes do IBS e da CBS, ressalvado o disposto no <a href="#">inciso II do § 1º do art. 156-A da Constituição Federal:</a>'
    ),
    P(
        'IV - nanoempreendedor, assim entendido a pessoa física que tenha auferido receita bruta inferior a 50% (cinquenta por cento) do limite estabelecido para adesão ao regime do MEI previsto no <a href="Lcp123.htm#art18a§1">§ 1º do art. 18-A</a> observado ainda o disposto nos <a href="#">§§ 4º</a> e <a href="#">4º-B do referido artigo da Lei Complementar nº 123, de 14 de dezembro de 2006</a>, e não tenha aderido a esse regime; e'
    ),
    P(
        "§ 1º Poderão optar pelo regime regular do IBS e da CBS, observado o disposto no § 6º do art. 41 desta Lei Complementar:"
    ),
    P("§ 5º (VETADO)."),
    P(
        "§ 10. Para fins de enquadramento como nanoempreendedor nos termos do inciso IV do caput deste artigo, será considerada como receita bruta da pessoa física prestadora de serviço de transporte privado individual de passageiros ou de entrega de bens, inclusive na hipótese em que houver intermediação por plataformas digitais, 25% (vinte e cinco por cento) do valor bruto mensal recebido."
        + N227
    ),
]
parts += [C("Seção VIII"), C("Das Modalidades de Extinção dos Débitos")]
parts += [
    P(
        '<a name="art27"></a>Art. 27. Os débitos do IBS e da CBS decorrentes da incidência sobre operações com bens ou com serviços serão extintos mediante as seguintes modalidades:'
    ),
    P(
        '<a name="art34"></a>Art. 34. Deverão ser observadas ainda as seguintes regras para o <i>split</i> <i>payment</i>:'
    ),
]
parts += [C("Seção XI"), C("Dos Regimes de Apuração")]
parts += [
    P(
        '<a name="art41"></a>Art. 41. O regime regular do IBS e da CBS compreende todas as regras de incidência e de apuração previstas nesta Lei Complementar, incluindo aquelas aplicáveis aos regimes diferenciados e aos regimes específicos.'
    ),
    P(
        "§ 2º Os contribuintes optantes pelo Simples Nacional ou pelo MEI ficam sujeitos às regras desses regimes."
    ),
    P(
        "§ 3º Os optantes pelo Simples Nacional poderão exercer a opção de apurar e recolher o IBS e a CBS pelo regime regular, hipótese na qual o IBS e a CBS serão apurados e recolhidos conforme o disposto nesta Lei Complementar."
    ),
]
parts += [C("Seção XII"), C("Da Não Cumulatividade")]
parts += [
    P(
        '<a name="art47"></a>Art. 47. O contribuinte sujeito ao regime regular poderá apropriar créditos do IBS e da CBS quando ocorrer a extinção por qualquer das modalidades previstas no art. 27 dos débitos relativos às operações em que seja adquirente, excetuadas exclusivamente aquelas consideradas de uso ou consumo pessoal, nos termos do art. 57 desta Lei Complementar, e as demais hipóteses previstas nesta Lei Complementar.'
    ),
    P(
        "§ 3º O disposto neste artigo aplica-se, inclusive, nas aquisições de bem ou serviço fornecido por optante pelo Simples Nacional."
    ),
    P(
        "I - não será permitida a apropriação de créditos do IBS e da CBS pelo optante pelo Simples Nacional; e"
    ),
    P(
        "II - será permitida ao contribuinte sujeito ao regime regular do IBS e da CBS a apropriação de créditos do IBS e da CBS correspondentes aos valores desses tributos pagos na aquisição de bens e de serviços de optante pelo Simples Nacional, em montante equivalente ao devido por meio desse regime."
    ),
]
parts += [
    P(
        '<a name="art112"></a>Art. 112. Serão devolvidos, nos termos e limites previstos neste Capítulo, para pessoas físicas que forem integrantes de famílias de baixa renda:'
    ),
    P(
        '<a name="art121"></a>Art. 121. As devoluções dos tributos a pessoas físicas de que trata este Capítulo serão deduzidas da arrecadação, mediante anulação da respectiva receita.'
    ),
]
parts += [
    P(
        '<a name="art125"></a>Art. 125. Ficam reduzidas a zero as alíquotas do IBS e da CBS incidentes sobre as vendas de produtos destinados à alimentação humana relacionados no <a href="#anexo1">Anexo I desta Lei Complementar</a>, com a especificação das respectivas classificações da NCM/SH, que compõem a Cesta Básica Nacional de Alimentos, criada nos termos do <a href="#">art. 8º da Emenda Constitucional nº 132, de 20 de dezembro de 2023.</a>'
    ),
    P(
        '<a name="art126"></a>Art. 126. Ficam instituídos regimes diferenciados do IBS e da CBS, de maneira uniforme em todo o território nacional, conforme estabelecido neste Título, com a aplicação de alíquotas reduzidas ou com a concessão de créditos presumidos, assegurados os respectivos ajustes nas alíquotas de referência do IBS e da CBS, com vistas a reequilibrar a arrecadação.'
    ),
    P(
        '<a name="art127"></a>Art. 127. Ficam reduzidas em 30% (trinta por cento) as alíquotas do IBS e da CBS incidentes sobre a prestação de serviços pelos seguintes profissionais, que exercerem atividades intelectuais de natureza científica, literária ou artística, submetidas à fiscalização por conselho profissional:'
    ),
    P("II - advogados;"),
    P("VII - contabilistas;"),
    P(
        '<a name="art128"></a>Art. 128. Desde que observadas as definições e demais disposições deste Capítulo, ficam reduzidas em 60% (sessenta por cento) as alíquotas do IBS e da CBS incidentes sobre operações com:'
    ),
    P("II - serviços de saúde;"),
    P(
        '<a name="art129"></a>Art. 129. Ficam reduzidas em 60% (sessenta por cento) as alíquotas do IBS e da CBS incidentes sobre o fornecimento dos serviços de educação relacionados no <a href="#anexo2">Anexo II desta Lei Complementar</a>, com a especificação das respectivas classificações da Nomenclatura Brasileira de Serviços, Intangíveis e Outras Operações que Produzam Variações no Patrimônio (NBS).'
    ),
    C("Dos Serviços de Saúde"),
    P(
        '<a name="art130"></a>Art. 130. Ficam reduzidas em 60% (sessenta por cento) as alíquotas do IBS e da CBS incidentes sobre o fornecimento dos serviços de saúde relacionados no <a href="#anexo3">Anexo III desta Lei Complementar,</a> com a especificação das respectivas classificações da NBS.'
    ),
    P(
        "Parágrafo único. Não integram a base de cálculo do IBS e da CBS dos serviços de saúde de que trata o caput deste artigo os valores glosados pela auditoria médica dos planos de assistência à saúde e não pagos."
    ),
]
parts += [
    P(
        '<a name="art260"></a>Art. 260. Na operação de locação, cessão onerosa ou arrendamento de bem imóvel para uso residencial realizada por contribuinte sujeito ao regime regular do IBS e da CBS, poderá ser deduzido da base de cálculo do IBS e da CBS redutor social no valor de R$ 600,00 (seiscentos reais), por mês, por bem imóvel, até o limite do valor da base de cálculo.'
        + N227
    ),
    P(
        '<a name="art261"></a>Art. 261. As alíquotas do IBS e da CBS relativas às operações de que trata este Capítulo ficam reduzidas em 50% (cinquenta por cento).'
    ),
    P(
        "Parágrafo único. As alíquotas do IBS e da CBS relativas às operações de locação, cessão onerosa e arrendamento de bens imóveis ficam reduzidas em 70% (setenta por cento)."
    ),
    P(
        '<a name="art262"></a>Art. 262. Na incorporação imobiliária e no parcelamento de solo, o IBS e a CBS incidentes na alienação das unidades imobiliárias serão devidos em cada pagamento.'
    ),
]
parts += [
    P(
        '<a name="art341c"></a>Art. 341-C. É instituída a Unidade Padrão Fiscal dos Tributos sobre Bens e Serviços (UPF), no valor de R$ 200,00 (duzentos reais), a ser atualizada anualmente pela variação do IPCA ou de outro índice que vier a substituí-lo.'
        + I227
    ),
    P(
        '<a name="art341f"></a>Art. 341-F. Aplica-se a multa de 75% (setenta e cinco por cento), nos casos de lançamento de ofício:'
        + I227
    ),
    P(
        '<a name="art343"></a>Art. 343. Em relação aos fatos geradores ocorridos de 1º de janeiro a 31 de dezembro de 2026, o IBS será cobrado mediante aplicação da alíquota estadual de 0,1% (um décimo por cento).'
    ),
    P(
        '<a name="art344"></a>Art. 344. Em relação aos fatos geradores ocorridos de 1º de janeiro de 2027 a 31 de dezembro de 2028, o IBS será cobrado à alíquota estadual de 0,05% (cinco centésimos por cento) e à alíquota municipal de 0,05% (cinco centésimos por cento).'
    ),
    P(
        '<a name="art345"></a>Art. 345. A transição para a CBS atenderá aos critérios estabelecidos nesta Seção e nos seguintes dispositivos:'
    ),
    P(
        '<a name="art346"></a>Art. 346. Em relação aos fatos geradores ocorridos de 1º de janeiro a 31 de dezembro de 2026, a CBS será cobrada mediante aplicação da alíquota de 0,9% (nove décimos por cento).'
    ),
    P(
        '<a name="art347"></a>Art. 347. Em relação aos fatos geradores ocorridos de 1º de janeiro de 2027 a 31 de dezembro de 2028, a alíquota da CBS será aquela fixada nos termos do inciso I do caput e dos §§ 2º e 3º, todos do art. 14, reduzida em 0,1 (um décimo) ponto percentual, exceto em relação aos combustíveis sujeitos ao regime específico de que tratam os arts. 172 a 180 desta Lei Complementar.'
    ),
    P(
        '<a name="art348"></a>Art. 348. Em relação aos fatos geradores ocorridos de 1º de janeiro a 31 de dezembro de 2026:'
    ),
    P(
        "§ 1º Fica dispensado o recolhimento do IBS e da CBS relativo aos fatos geradores ocorridos no período indicado no caput em relação aos sujeitos passivos que cumprirem as obrigações acessórias previstas na legislação."
    ),
    P(
        '§ 2º O sujeito passivo dispensado do recolhimento na forma do § 1º permanece obrigado ao pagamento integral das Contribuições previstas no <a href="#">art. 195, inciso I, alínea “b”,</a> e <a href="#">inciso IV</a>, e da contribuição para o Programa de Integração Social a que se refere o <a href="#">art. 239, ambos da Constituição Federal</a>.'
    ),
    P(
        '<a name="art349"></a>Art. 349. Observadas a forma de cálculo e os limites previstos nesta Seção, resolução do Senado Federal fixará:'
    ),
    C("LIVRO II"),
    C("DO IMPOSTO SELETIVO"),
    P(
        '<a name="art409"></a>Art. 409. Fica instituído o Imposto Seletivo, de que trata o <a href="#">inciso VIII do art. 153 da Constituição Federal</a>, incidente sobre a produção, extração, comercialização ou importação de bens e serviços prejudiciais à saúde ou ao meio ambiente.'
    ),
    P("Brasília, 16 de janeiro de 2025; 204º da Independência e 137º da República."),
    P("Este texto não substitui o publicado no DOU de 16.1.2025"),
    "</body></html>\n",
]
html = "".join(parts)
from pathlib import Path  # noqa: E402

(Path(__file__).parent / "lc214_amostra.html").write_bytes(html.encode("cp1252"))
print(len(html))
