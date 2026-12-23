"""Testes locais do catálogo USES; não abrem navegador nem alteram o CSV real."""
import csv
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from services import uses_catalog, uses_ia
from services import uses_catalog as catalogo
from services.orcamento_api import _associar_catalogo


class UsesCatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='jrs_uses_catalog_')
        self.old_path = uses_catalog.CATALOG_PATH
        uses_catalog.CATALOG_PATH = Path(self.tmp.name) / 'catalog.csv'
        self.write_rows([
            ['1', 'Filtro de Óleo Motor', 'Peça', '1', 'Lubrificante', 'Ativo', 'UN'],
            ['2', 'Revisão Periódica 10.000 km', 'Serviço', '1', 'Manutenção', 'Ativo', 'UN'],
            ['3', 'Filtro de Combustível Antigo', 'Peça', '1', 'Manutenção', 'Inativo', 'UN'],
            ['4', 'Bujão Roscado', 'Peça', '1', 'Manutenção', 'Ativo', 'UN'],
            ['5', 'Alinhamento e Balanceamento', 'Serviço', '1', 'Manutenção', 'Ativo', 'UN'],
            ['6', 'Alinhamento passeio', 'Serviço', '1', 'Manutenção', 'Ativo', 'UN'],
            ['7', 'Balanceamento roda coluna passeio', 'Serviço', '1', 'Manutenção', 'Ativo', 'UN'],
            ['8', 'Mao de Obra', 'Serviço', '1', 'Manutenção', 'Ativo', 'UN'],
            ['9', 'Mao de Obra Montagem e Desmontagem Para-Choque e Radiadores', 'Serviço', '1', 'Manutenção', 'Ativo', 'UN'],
        ])
        uses_catalog.carregar_catalogo.cache_clear()
        uses_catalog.associar_item.cache_clear()

    def tearDown(self):
        uses_catalog.carregar_catalogo.cache_clear()
        uses_catalog.associar_item.cache_clear()
        uses_catalog.CATALOG_PATH = self.old_path
        self.tmp.cleanup()

    def write_rows(self, rows):
        with uses_catalog.CATALOG_PATH.open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f, delimiter=';')
            writer.writerow(['Código', 'Descrição', 'Tipo', 'Quantidade', 'Classificação contábil', 'Situação', 'Unidade'])
            writer.writerows(rows)

    def test_normaliza_acento_plural_e_ar_condicionado(self):
        self.assertEqual(uses_catalog.normalizar('Filtros de Óleo Motor'), 'filtro oleo motor')
        self.assertEqual(uses_catalog.normalizar('Filtro do ar/c'), 'filtro ar condicionado')

    def test_associa_item_exato_e_retorna_codigo_e_tipo(self):
        match = uses_catalog.associar_item('Filtros de óleo motor')
        self.assertEqual(match['code'], '1')
        self.assertEqual(match['description'], 'Filtro de Óleo Motor')
        self.assertEqual(match['type'], 'Peça')
        self.assertEqual(match['method'], 'exato')

    def test_nao_associa_item_inativo_ou_sem_contexto(self):
        self.assertIsNone(uses_catalog.associar_item('Filtro de Combustível Antigo'))
        self.assertIsNone(uses_catalog.associar_item('zzzzxyz'))

    def test_associa_variacoes_comuns_sem_fuzzy_amplo(self):
        self.assertEqual(uses_catalog.associar_item('Bujão Rosca')['code'], '4')
        self.assertEqual(uses_catalog.associar_item('Kit alinhamento e balanceamento')['code'], '5')
        self.assertEqual(uses_catalog.associar_item('Alinhamento 3D (Passeio)')['code'], '6')
        self.assertEqual(uses_catalog.associar_item('Balanceamento (Passeio)')['code'], '7')

    def test_diferentes_maos_de_obra_usam_o_cadastro_generico(self):
        primeiro = uses_catalog.associar_item('Mao de obra subst. valv canister')
        segundo = uses_catalog.associar_item('Mao de obra bucha barra estabilizadora')
        self.assertEqual(primeiro['code'], '8')
        self.assertEqual(segundo['code'], '8')
        self.assertEqual(primeiro['method'], 'mao_de_obra_generica')
        self.assertEqual(segundo['method'], 'mao_de_obra_generica')
        self.assertLess(primeiro['score'], 0.86)

    def test_mao_de_obra_especifica_aproximada_tem_prioridade_sobre_generica(self):
        match = uses_catalog.associar_item(
            'Mao de obra montagem e desmontagem para-choque e radiadorex'
        )
        self.assertEqual(match['code'], '9')
        self.assertEqual(match['method'], 'aproximado')


class AssociacaoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        pasta = Path(self.tmp.name)
        self.caminhos = patch.multiple(
            catalogo, CATALOG_PATH=pasta / 'catalogo.csv')
        self.caminhos.start()
        self.apelidos = patch.multiple(
            uses_ia, APELIDOS_PATH=pasta / 'apelidos.json',
            APRENDIDAS_PATH=pasta / 'aprendidas.json')
        self.apelidos.start()
        uses_ia.APELIDOS_PATH.write_text(json.dumps({
            'OLEO MOTOR 5W40 SINT': '5', 'troca de lampada': '10'
        }), encoding='utf-8')
        with catalogo.CATALOG_PATH.open('w', encoding='utf-8-sig', newline='') as f:
            w = csv.writer(f, delimiter=';')
            w.writerow(['Código', 'Descrição', 'Tipo', 'Quantidade',
                        'Classificação contábil', 'Situação', 'Unidade'])
            for codigo, nome, tipo in [
                ('5', 'Oleo Sintetico 5w40 / Oleo Motor', 'Peça'),
                ('1727', 'Oleo de motor para 10.000km', 'Peça'),
                ('2637', 'Pneu 195/65R15 Comforser', 'Peça'),
                ('2390', 'pneus 205/60r15 comforser', 'Peça'),
                ('45', 'Pneu 225/60R17 Comforser CF1100', 'Peça'),
                ('44', 'Pneu 195/65R15 Barum', 'Peça'),
                ('1', 'Filtro de Oleo', 'Peça'),
                ('923', 'Filtro de Ar', 'Peça'),
                ('647', 'Filtro de Ar Condicionado', 'Peça'),
                ('50', 'Lampada H4', 'Peça'),
                ('51', 'Lampada H7', 'Peça'),
                ('52', 'Lampada 2 polos', 'Peça'),
                ('10', 'Mao de Obra', 'Serviço'),
                ('6', 'Alinhamento paseio', 'Serviço'),
                ('7', 'Balanceamento roda coluna passeio', 'Serviço'),
                ('2405', 'Mao de obra lampada farol', 'Serviço'),
                ('2273', 'Reparo lampada', 'Serviço'),
                ('11', 'Mao de obra troca bucha dianteira direita', 'Serviço'),
                ('4340', 'troca valcula de canister', 'Serviço'),
                ('1713', 'Subs da bucha da barra', 'Serviço'),
                ('4752', 'PNEU 205/60R15 REFLEX RH02 IRONHEAD', 'Peça'),
                ('4870', 'PNEUS 195/65R15 TOURING COTECHOO', 'Peça'),
                ('2362', 'PNEU 205/60R15 LING LONG CROSS', 'Peça'),
                ('41', 'Bucha da Bandeja', 'Peça'),
                ('2000', 'Bucha da barra estabilizadora', 'Peça'),
                ('1573', 'Coxim do motor', 'Peça'),
                ('3474', 'Kit Batente amortecedor diant', 'Peça'),
                ('475', 'Palheta', 'Peça'),
                ('3612', 'N90288901 BUJAO ESCOAMENTO', 'Peça'),
                ('113', 'Aditivo de radiador', 'Peça'),
                ('552', 'Mao de Obra de Revisao', 'Serviço'),
                ('231', 'Serviços primeira revisao', 'Serviço'),
                ('1506', 'Mano de obra suspensao', 'Serviço'),
                ('1410', 'mao de obra serviço de suspensao e troca do sensor', 'Serviço'),
                ('3376', 'Lampada esmagada 12v', 'Peça'),
                ('1455', 'Lampada 1 polo', 'Peça'),
                ('931', 'Lampada halogena H4 12V60W Inc.', 'Peça'),
                ('2393', 'Anel do Bujao', 'Peça'),
                ('353', 'oleo compressor', 'Peça'),
                ('944', 'paralama esquerdo', 'Peça'),
                ('147', 'farol esq', 'Peça'),
                ('99', 'Capo Dianteiro', 'Peça'),
                ('14', 'Balanceamento', 'Serviço'),
                ('106', 'alinhamento direcao', 'Serviço'),
            ]:
                w.writerow([codigo, nome, tipo, '1', '', 'Ativo', 'UN'])
        catalogo.carregar_catalogo.cache_clear()
        catalogo.associar_item.cache_clear()

    def tearDown(self):
        catalogo.carregar_catalogo.cache_clear()
        catalogo.associar_item.cache_clear()
        self.apelidos.stop()
        self.caminhos.stop()
        self.tmp.cleanup()

    def test_pneu_medida_marca_e_modelo(self):
        for texto, codigo in [
            ('16379 195/65R15 PNEU COMFORSER CF510 91H 195/65R15 PNEU', '2637'),
            ('Comforser 205/60 R15', '2390'),
            ('Pneus 195/65 R15 Barum', '44'),
        ]:
            with self.subTest(texto=texto):
                self.assertEqual(uses_ia.associar(texto)['code'], codigo)
        self.assertIsNone(uses_ia.associar('Pneu 195/65R15 Michelin'))
        self.assertIsNone(uses_ia.associar('Pneu 195/65R16 Comforser'))
        self.assertIsNone(uses_ia.associar('Pneu 225/60R17 Comforser CF510'))

    def test_oleo_motor_usa_cadastro_definido(self):
        for texto in ['OLEO MOTOR 5W40 SINT', 'Oleo de motor 15W40',
                      '14275 5W40 PETRONAS SELENIA PERFORM',
                      'Oleo sintetico 0W20 / Oleo Motor']:
            with self.subTest(texto=texto):
                self.assertEqual(uses_ia.associar(texto)['code'], '1727')
        for texto in ['Filtro de oleo do motor', 'Oleo de cambio 75W90',
                      'Tampa oleo motor', 'Troca de oleo motor']:
            with self.subTest(texto=texto):
                self.assertNotEqual((uses_ia.associar(texto) or {}).get('code'), '1727')

    def test_filtros_com_codigos_e_descricao(self):
        for texto, codigo in [
            ('PSL545 FILTRO DE OLEO DO MOTOR', '1'),
            ('ARL6080 - FILTRO DE AR 0986B02379', '923'),
            ('FAC303 FILTRO AR CONDICIONADO', '647'),
        ]:
            self.assertEqual(uses_ia.associar(texto)['code'], codigo)

    def test_especificacoes_nao_podem_ser_trocadas(self):
        for texto, proibido in [('Lampada halogena H7', '50'),
                                ('Lampada 1 polo', '52')]:
            with self.subTest(texto=texto):
                resultado = catalogo.associar_item(texto)
                self.assertNotEqual((resultado or {}).get('code'), proibido)

    def test_variacoes_observadas_nos_documentos(self):
        exemplos = [
            ('PN 205/60R15 91V REFLEX RH02 IRONHEAD', '4752'),
            ('195/65r15 91H CH01 TOURING COTECHOO', '4870'),
            ('PNEU 205/60/15 LING LONG CROSS', '2362'),
            ('MOTUL 0W20', '1727'),
            ('MOPAR MAXPRO SYNTHETIC 0W20', '1727'),
            ('FILTRO LUBRIF GOL 1.0 8V', '1'),
            ('BUCHA BANDEJA GOL G6/GOLF/UP', '41'),
            ('BUCHA BARRA ESTAB DIANT FOX/POLO', '2000'),
            ('COXIM MOTOR DIANT POLO/FOX', '1573'),
            ('KIT BAT AMORT DIANT GOL/VOY', '3474'),
            ('S402-Palheta', '475'),
            ('BUJAO DE ESCOAMENTO', '3612'),
            ('ADITIVO RADIADOR 1L PRONTO USO ROSA', '113'),
            ('SERVICO REVISAO', '552'),
            ('0010C21 1A. REVISAO FLEX - KM OU', '231'),
            ('MAO DE OBRA SUSPENSAO', '1506'),
            ('ALINHAMENTO CARRO PASSEIO / UTILITARIO LEVE', '6'),
            ('BALANCEAMENTO CARRO PASSEIO/ UTILITARIO 13/14/15', '7'),
            ('BALANCEAMENTO RODA (ARO 13/14/15)', '14'),
            ('ALINHAMENTO DIRECAO GEOMETRIA VEICULAR CAR', '106'),
            ('1 0010C21 1A. REVISAO FLEX - KM OU', '231'),
            ('OLEO OW20 SINTETICO MENZOIL RACE', '1727'),
            ('LAMPADA ESMAGADA GDE 12V 1POLO 03A07', '3376'),
            ('LAMP. 1 POLO BRANCA - 12V', '1455'),
            ('LAMP. H4 FAROL 60/SSW - 12V', '931'),
            ('Anel bujao carter LP', '2393'),
            ('OLEO PCOMPRESSOR AR CONDICIONADO', '353'),
            ('PARALAMA LADO ESQ', '944'),
            ('FAROL LADO ESQ', '147'),
            ('capo', '99'),
        ]
        for texto, codigo in exemplos:
            with self.subTest(texto=texto):
                resultado = uses_ia.associar(texto)
                self.assertEqual((resultado or {}).get('code'), codigo)

    def test_servico_generico_nao_adiciona_componente(self):
        resultado = uses_ia.associar('TROCA DAS LAMPADAS MEIA LUZ DIANT')
        self.assertNotEqual((resultado or {}).get('code'), '1410')
        resultado = uses_ia.associar('MAO DE OBRA SUSPENSAO')
        self.assertNotEqual((resultado or {}).get('code'), '1410')

    def test_servicos_preservam_tipo_e_posicao(self):
        self.assertEqual(uses_ia.associar('Mao de obra lampada farol')['code'], '2405')
        self.assertEqual(uses_ia.associar('Reparo lampada')['code'], '2273')
        resultado = catalogo.associar_item('Mao de obra troca bucha traseira esquerda')
        self.assertNotEqual((resultado or {}).get('code'), '11')

    def test_servicos_com_abreviacoes_e_erro_de_grafia(self):
        for texto, codigo in [
            ('MAO DE OBRA SUBST VALV CANISTER', '4340'),
            ('MAO DE OBRA BUCHA BARRA ESTB', '1713'),
        ]:
            with self.subTest(texto=texto):
                resultado = uses_ia.associar(texto)
                self.assertEqual(resultado['code'], codigo)
                self.assertEqual(resultado['method'], 'aproximado')

    def test_regra_precede_codigo_da_oficina_e_preserva_original(self):
        itens = [{'name': 'Oleo motor 5W40', 'source_code': '123'}]
        with patch.object(uses_ia, 'associar_codigo') as codigo:
            self.assertTrue(_associar_catalogo(itens))
        codigo.assert_not_called()
        self.assertEqual(itens[0]['catalog_match']['code'], '1727')
        self.assertEqual(itens[0]['source_name'], 'Oleo motor 5W40')
        self.assertEqual(itens[0]['name'], 'Oleo de motor para 10.000km')

    def test_sem_consulta_externa_quando_nao_ha_match(self):
        with patch.object(uses_ia, 'perguntar_ia') as consulta:
            self.assertIsNone(uses_ia.associar('zzzzxyz desconhecido'))
        consulta.assert_not_called()


if __name__ == '__main__':
    unittest.main(verbosity=2)
