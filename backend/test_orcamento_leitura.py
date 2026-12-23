"""Testes locais da leitura de orçamento. Nenhuma integração é executada."""
import importlib.util
import io
import unittest
from unittest.mock import patch

from flask import Flask

from services.orcamento_api import ler_requisicao
from services.orcamento_leitura import extrair_orcamento
from services.orcamento_ocr import ler_documento


class LeituraTest(unittest.TestCase):
    def test_quantidade_e_total(self):
        texto = ('Oficina Central Ltda\nPlaca: ABC1D23\n'
                 'Qtde Descrição Unitário Total\n4,5 Óleo motor P 40,00 180,00\n'
                 '1 Filtro de óleo P 30,00 30,00\nTotal Geral: 210,00')
        q = extrair_orcamento(texto)
        self.assertEqual(q['plate'], 'ABC1D23')
        self.assertEqual(q['total'], 210)
        self.assertFalse(q['needs_review'])
        self.assertEqual(q['items'][0]['qty'], '4,5')
        self.assertEqual(q['items'][0]['price'], '40,00')

    def test_total_divergente_exige_revisao(self):
        q = extrair_orcamento('Oficina Central Ltda\nPlaca: ABC1D23\n'
                              '1 Filtro de óleo 30,00 30,00\nTotal Geral: 40,00')
        self.assertTrue(q['needs_review'])
        self.assertIn('A soma dos itens difere do total informado.', q['warnings'])

    def test_total_ausente_exige_revisao(self):
        q = extrair_orcamento('Oficina Central Ltda\nPlaca: ABC1D23\n1 Alinhamento 90,00')
        self.assertFalse(q['total_informado'])
        self.assertTrue(q['needs_review'])

    def test_total_sem_simbolo(self):
        q = extrair_orcamento('Oficina Central Ltda\nPlaca: ABC1D23\n'
                              '1 Alinhamento 90,00 90,00\nTotal 90,00')
        self.assertTrue(q['total_informado'])
        self.assertFalse(q['needs_review'])

    def test_servicos_separados_e_cortesia(self):
        q = extrair_orcamento('Oficina Central Ltda\nPlaca: ABC1D23\n'
                              '1 Mão de obra suspensão 80,00 80,00\n'
                              '1 Mão de obra revisão 60,00 60,00\n'
                              '1 Rodízio CORTESIA\nTotal Geral: 140,00')
        self.assertEqual(len(q['items']), 3)
        self.assertNotEqual(q['items'][0]['name'], q['items'][1]['name'])
        self.assertEqual(q['items'][2]['price'], '0,00')

    def test_total_em_cabecalho_nao_usa_percentual(self):
        q = extrair_orcamento('Mão de obra TOTAL DO ORÇAMENTO\n'
                              'Funilaria (3,79%) R$ 42,00\nPlaca: ABC1D23')
        self.assertFalse(q['total_informado'])
        self.assertTrue(q['needs_review'])

    def test_documento_fiscal_exige_revisao(self):
        q = extrair_orcamento('DANFE\nOficina Central Ltda\nPlaca: ABC1D23\n'
                              '1 Filtro de óleo 30,00 30,00\nTotal Geral: 30,00')
        self.assertTrue(q['needs_review'])

    def test_ocr_baixo_exige_revisao(self):
        q = extrair_orcamento('Oficina Central Ltda\nPlaca: ABC1D23\n'
                              '1 Filtro de óleo 30,00 30,00\nTotal Geral: 30,00',
                              {'source': 'ocr', 'ocr_confidence': .4})
        self.assertTrue(q['needs_review'])
        self.assertLessEqual(q['confidence'], .55)

    def test_quantidade_com_unidade_e_desconto(self):
        q = extrair_orcamento('Oficina Central Ltda\nPlaca: ABC1D23\n'
                              'Produto Quantidade UN Valor Unitário Desconto Valor Total\n'
                              '64193 Lâmpada farol H4 1 UN R$60,00 R$0,00 R$60,00\n'
                              '4301 Lâmpada pingo 2 UN R$25,00 R$0,00 R$50,00\nTotal: 110,00')
        self.assertEqual([(x['qty'], x['price']) for x in q['items']], [('1', '60,00'), ('2', '25,00')])
        self.assertFalse(q['needs_review'])

    def test_ocr_quantidade_ajustada_fica_para_revisao(self):
        q = extrair_orcamento('Oficina Central Ltda\nPlaca: ABC1D23\n'
                              'Qtde Descrição Unitário Total\n45 Óleo motor P 42,00 189,00\n'
                              'Total Geral: 189,00', {'source': 'ocr', 'ocr_confidence': .9})
        self.assertEqual(q['items'][0]['qty'], '4,5')
        self.assertTrue(q['needs_review'])

    def test_servico_sem_quantidade_fica_em_branco_para_revisao(self):
        texto = ('Oficina Central Ltda\nPlaca: ABC1D23\nServiços\n'
                 'Mão de obra elétrica R$ 80,00\nMão de obra revisão R$ 60,00\n'
                 'Total Geral: 140,00')
        q = extrair_orcamento(texto)
        self.assertEqual(len(q['items']), 2)
        self.assertEqual(q['items'][0]['qty'], '')
        self.assertNotEqual(q['items'][0]['name'], q['items'][1]['name'])
        self.assertTrue(q['needs_review'])

    def test_linha_sem_quantidade_nao_conciliada_e_descartada(self):
        q = extrair_orcamento('Oficina Central Ltda\nPlaca: ABC1D23\nServiços\n'
                              'Mão de obra elétrica R$ 80,00\nTotal Geral: 90,00')
        self.assertEqual(q['items'], [])
        self.assertTrue(q['needs_review'])

    def test_linha_numerica_continua_sem_consumir_proximo_item(self):
        texto = ('Oficina Central Ltda\nPlaca: ABC1D23\n'
                 'Cod. Descrição Valor un. Qtd Valor Total\n'
                 '1429 OLEO DO MOTOR R$ 50,00\n4 R$ 0,00 R$ 200,00\n'
                 '1 FILTRO DE OLEO R$ 35,00\n1 FILTRO DE AR R$ 35,00\n'
                 'Total Geral: 270,00')
        q = extrair_orcamento(texto)
        self.assertEqual(len(q['items']), 3)
        self.assertEqual(q['items'][0]['qty'], '4')
        self.assertEqual(q['calculated_total'], 270)

    def test_cortesia_auxiliar_exige_colunas_e_nao_duplica(self):
        from services.orcamento_ocr_auxiliar import _cortesias

        def palavra(texto, x, y):
            return {'text': texto, 'x': x, 'y': y, 'width': 30, 'height': 12}

        palavras = [palavra(t, x, 10) for t, x in (
            ('CODIGO', 10), ('DESCRICAO', 80), ('QTDE', 300), ('PRECO', 400), ('TOTAL', 500))]
        palavras += [palavra(t, x, 50) for t, x in (
            ('14', 10), ('RODIZIO', 80), ('1', 300), ('0,00', 400), ('0,00', 500))]
        self.assertEqual(_cortesias(palavras, []), ['1 RODIZIO 0,00 0,00'])
        self.assertEqual(_cortesias(palavras, [{'name': 'Rodízio'}]), [])

    def test_tabela_auxiliar_precisa_conciliar_o_total(self):
        from services.orcamento_ocr_auxiliar import _tabela

        def palavra(texto, x, y):
            return {'text': texto, 'x': x, 'y': y, 'width': 30, 'height': 12}

        palavras = [palavra(t, x, 10) for t, x in (
            ('CODIGO', 10), ('DESCRICAO', 100), ('QTDE', 400), ('PRECO', 500), ('TOTAL', 600))]
        for y, valores in ((50, ('1', 'Filtro', '1', '30,00', '30,00')),
                           (80, ('2', 'Servico', '2', '20,00', '40,00'))):
            palavras += [palavra(t, x, y) for t, x in zip(valores, (10, 100, 400, 500, 600))]
        palavras += [palavra('TOTAL', 500, 120), palavra('GERAL', 550, 120), palavra('70,00', 650, 120)]
        self.assertIn('Total Geral: 70,00', _tabela(palavras))
        palavras[-1]['text'] = '80,00'
        self.assertIsNone(_tabela(palavras))

    def test_imagem_usa_leitura_local(self):
        from PIL import Image
        arquivo = io.BytesIO()
        Image.new('RGB', (100, 100), 'white').save(arquivo, format='PNG')
        with patch('services.orcamento_ocr._ler_imagem', return_value=('texto', .8, 'ABC1D23', False)):
            origem = ler_documento(arquivo.getvalue(), '.png')
        self.assertEqual(origem['source'], 'ocr')
        self.assertEqual(origem['plate'], 'ABC1D23')

    @unittest.skipUnless(importlib.util.find_spec('reportlab'), 'reportlab indisponível')
    def test_pdf_colunas_posicionadas(self):
        from reportlab.pdfgen import canvas
        arquivo = io.BytesIO()
        c = canvas.Canvas(arquivo)
        c.drawString(30, 790, 'Oficina Central Ltda')
        c.drawString(30, 770, 'Placa: ABC1D23')
        for y, valores in [(730, ['Codigo', 'Descrição', 'Marca', 'Qtde.', 'UN', 'Vlr. Unit.', 'Vlr. Total']),
                           (710, ['12345', 'Filtro de óleo', 'Marca A', '2,000', 'UN', '30,00', '60,00']),
                           (680, ['Total Geral: 60,00'])]:
            for x, valor in zip([30, 85, 230, 330, 375, 420, 490], valores):
                c.drawString(x, y, valor)
        c.save()
        origem = ler_documento(arquivo.getvalue(), '.pdf')
        q = extrair_orcamento(origem['text'], origem)
        self.assertEqual(len(q['items']), 1)
        self.assertEqual(q['items'][0]['name'], 'Filtro de óleo')
        self.assertEqual(q['items'][0]['price'], '30,00')


class RequisicaoTest(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.add_url_rule('/ler', view_func=ler_requisicao, methods=['POST'])
        self.client = app.test_client()

    def test_sem_arquivo_ou_texto(self):
        self.assertEqual(self.client.post('/ler').status_code, 400)

    def test_texto_devolve_rascunho(self):
        with patch('services.orcamento_api._associar_catalogo', return_value=True):
            resposta = self.client.post('/ler', data={'text': 'Placa: ABC1D23\n'
                '1 Alinhamento 90,00 90,00\nTotal Geral: 90,00'})
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json['quote']['total'], 90)
        self.assertTrue(resposta.json['quote']['needs_review'])

    def test_formato_invalido(self):
        resposta = self.client.post('/ler', data={'file': (io.BytesIO(b'abc'), 'arquivo.txt')})
        self.assertEqual(resposta.status_code, 422)

    def test_maos_de_obra_genericas_exigem_revisao_e_mantem_descricoes(self):
        sugestao = {'code': '8', 'description': 'Mao de Obra', 'method': 'mao_de_obra_generica'}
        with patch('services.uses_catalog.associar_item', return_value=sugestao):
            resposta = self.client.post('/ler', data={'text':
                '1 Mão de obra válvula 80,00 80,00\n'
                '1 Mão de obra bucha 60,00 60,00\nTotal Geral: 140,00'})
        q = resposta.json['quote']
        self.assertTrue(q['needs_review'])
        self.assertEqual(len(q['items']), 2)
        self.assertNotEqual(q['items'][0]['name'], q['items'][1]['name'])
        self.assertEqual(q['items'][0]['catalog_match']['method'], 'mao_de_obra_generica')

    def test_associacao_aproximada_preserva_original_e_pede_revisao(self):
        sugestao = {'code': '9', 'description': 'Filtro de óleo', 'method': 'aproximado'}
        with patch('services.uses_catalog.associar_item', return_value=sugestao):
            resposta = self.client.post('/ler', data={'text':
                '1 Filtro oleo motor 30,00 30,00\nTotal Geral: 30,00'})
        item = resposta.json['quote']['items'][0]
        self.assertEqual(item['name'], 'Filtro de óleo')
        self.assertEqual(item['source_name'], 'Filtro oleo motor')
        self.assertTrue(resposta.json['quote']['needs_review'])


if __name__ == '__main__':
    unittest.main()
