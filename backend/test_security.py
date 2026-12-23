"""Testes de segurança da API (rodar na pasta backend:  python test_security.py).
Não abre navegador nem toca no seu banco real: usa pastas temporárias e uma fila falsa."""
import os
import sys
import tempfile
import unittest

_tmp = tempfile.mkdtemp(prefix='jrs_test_')
os.environ['JRS_DATA_DIR'] = os.path.join(_tmp, 'data')
os.environ['JRS_STORAGE_DIR'] = os.path.join(_tmp, 'storage')
os.environ['API_PASSWORD'] = 'senha-de-teste-123'
os.environ['CRLV_CPF_LOGIN'] = '000.000.000-00'
os.environ['CRLV_CNPJ_PADRAO'] = '00.000.000/0001-00'
os.environ['AUTH_MAX_FALHAS'] = '3'

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app as appmod  # noqa: E402
import security  # noqa: E402
import task_manager as tm  # noqa: E402

OK = {'X-API-Password': 'senha-de-teste-123'}
chamadas = []


def fila_falsa(task_type, target_func, args=(), kwargs=None, params=None):
    chamadas.append((task_type, args, params))
    return tm.create_task(task_type, params=params)


appmod.enqueue_task = fila_falsa


class Base(unittest.TestCase):
    def setUp(self):
        security._falhas.clear()
        security._bloqueados.clear()
        chamadas.clear()
        self.c = appmod.app.test_client()


class TestAutenticacao(Base):
    ROTAS_GET = [
        '/config-crlv', '/api/tasks', '/api/tasks/x', '/api/tasks/x/download',
    ]

    def test_rotas_get_exigem_senha(self):
        for r in self.ROTAS_GET:
            self.assertEqual(self.c.get(r).status_code, 401, r)

    def test_os_nao_exige_senha(self):
        self.assertEqual(self.c.get('/api/maintenance/create-os/x').status_code, 404)
        self.assertEqual(self.c.post('/api/maintenance/create-os', json={}).status_code, 400)

    def test_rotas_legadas_foram_removidas(self):
        for r in ['/status-lote', '/status-auto', '/status-crlv', '/baixar-crlv-pdf']:
            self.assertEqual(self.c.get(r, headers=OK).status_code, 404, r)

    def test_rotas_post_exigem_senha(self):
        for r in ['/iniciar-robo', '/processar-lista', '/gerar-crlv']:
            self.assertEqual(self.c.post(r, json={}).status_code, 401, r)

    def test_senha_correta_por_header_e_por_corpo(self):
        self.assertEqual(self.c.get('/config-crlv', headers=OK).status_code, 200)
        r = self.c.post('/iniciar-robo', json={'data': '10/11/2026', 'senha': 'senha-de-teste-123'})
        self.assertEqual(r.status_code, 200)

    def test_senha_com_acentos_vai_codificada_no_cabecalho(self):
        from urllib.parse import quote
        antiga = os.environ['API_PASSWORD']
        os.environ['API_PASSWORD'] = 'sénha çã 100%'
        try:
            r = self.c.get('/config-crlv', headers={'X-API-Password': quote('sénha çã 100%')})
            self.assertEqual(r.status_code, 200)
        finally:
            os.environ['API_PASSWORD'] = antiga

    def test_senha_nula_nao_passa(self):
        self.assertEqual(self.c.post('/iniciar-robo', json={'senha': None, 'data': '10/11/2026'}).status_code, 401)

    def test_sem_api_password_nega_tudo(self):
        antiga = os.environ.pop('API_PASSWORD')
        try:
            self.assertEqual(self.c.post('/iniciar-robo', json={'senha': None, 'data': '10/11/2026'}).status_code, 401)
            self.assertEqual(self.c.get('/config-crlv', headers={'X-API-Password': ''}).status_code, 401)
        finally:
            os.environ['API_PASSWORD'] = antiga

    def test_bloqueio_apos_falhas_e_recuperacao_com_senha_certa_nao_antes(self):
        for _ in range(3):
            self.assertEqual(self.c.get('/api/tasks', headers={'X-API-Password': 'errada'}).status_code, 401)
        r = self.c.get('/api/tasks', headers=OK)  # mesmo com a senha certa, está bloqueado
        self.assertEqual(r.status_code, 429)
        self.assertIn('Retry-After', r.headers)

    def test_requisicao_sem_senha_nao_conta_como_tentativa(self):
        for _ in range(10):
            self.assertEqual(self.c.get('/api/tasks').status_code, 401)
        self.assertEqual(self.c.get('/api/tasks', headers=OK).status_code, 200)

    def test_ip_real_vem_do_x_forwarded_for(self):
        for _ in range(3):
            self.c.get('/api/tasks', headers={'X-API-Password': 'errada', 'X-Forwarded-For': '203.0.113.9'})
        # outro IP não é afetado
        r = self.c.get('/api/tasks', headers={**OK, 'X-Forwarded-For': '198.51.100.7'})
        self.assertEqual(r.status_code, 200)

    def test_health_continua_publico(self):
        self.assertEqual(self.c.get('/health').status_code, 200)


class TestValidacao(Base):
    def post(self, rota, corpo):
        return self.c.post(rota, json=corpo, headers=OK)

    def test_data_invalida(self):
        self.assertEqual(self.post('/iniciar-robo', {'data': '31/02/2026'}).status_code, 400)
        self.assertEqual(self.post('/iniciar-robo', {'data': '<b>'}).status_code, 400)
        self.assertEqual(self.post('/iniciar-robo', {'data': '10/11/2026'}).status_code, 200)

    def test_placas_normalizadas_e_sem_duplicadas(self):
        r = self.post('/processar-lista', {'acao': 'adicionar', 'placas': 'tay-7d45\nTAY7D45\n  abc1234 '})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(chamadas[-1][1][1], ['TAY7D45', 'ABC1234'])

    def test_placa_invalida_e_lote_grande(self):
        self.assertEqual(self.post('/processar-lista', {'acao': 'adicionar', 'placas': 'AB<img>'}).status_code, 400)
        self.assertEqual(self.post('/processar-lista', {'acao': 'apagar', 'placas': 'TAY7D45'}).status_code, 400)
        enorme = '\n'.join(f'AAA{i:04d}' for i in range(301))
        self.assertEqual(self.post('/processar-lista', {'acao': 'adicionar', 'placas': enorme}).status_code, 400)

    def test_crlv_validacoes_e_cnpj_padrao(self):
        self.assertEqual(self.post('/gerar-crlv', {'renavam': '12', 'placa': 'TAY7D45'}).status_code, 400)
        self.assertEqual(self.post('/gerar-crlv', {'renavam': '01423266673', 'placa': "<script>"}).status_code, 400)
        self.assertEqual(self.post('/gerar-crlv', {'renavam': '01423266673', 'placa': 'TAY7D45', 'cnpj': '123'}).status_code, 400)
        r = self.post('/gerar-crlv', {'renavam': '01423266673', 'placa': 'tay-7d45'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(chamadas[-1][1], ('01423266673', 'TAY7D45', '00.000.000/0001-00'))

    def test_limit_invalido_nao_derruba(self):
        self.assertEqual(self.c.get('/api/tasks?limit=abc', headers=OK).status_code, 200)

    def test_corpo_muito_grande_rejeitado(self):
        r = self.c.post('/iniciar-robo', data='x' * (300 * 1024), headers={**OK, 'Content-Type': 'application/json'})
        self.assertEqual(r.status_code, 413)

    def test_pdf_de_orcamento_passa_do_limite_padrao_de_256kb(self):
        r = self.c.post('/api/maintenance/parse-quote', data={
            'text': 'x' * (300 * 1024),
        }, content_type='multipart/form-data')
        self.assertNotEqual(r.status_code, 413)

    def test_le_linhas_bfcar_com_colunas_coladas_e_descricao_quebrada(self):
        texto = '''BF CAR CENTRO AUTOMOTIVO LTDA
Produtos
Placa: UBE-3C71Veiculo: VW SAVEIRO KM: 51499
70,004OLEO MAXON ULTRA 5W40 SN ACEA A3/B4587743 280,00
35,002BUCHA DA BARRA ESTABILIZADORA SUSPENSAO
DIANTEIRA SAMPEL
555600 70,00
R$ 350,00Total Produtos ..:
Serviços
15,004BALANCEAMENTO (PASSEIO)558352 60,001938
R$ 60,00Total Serviços ..:'''
        r = self.c.post('/api/maintenance/parse-quote', data={'text': texto})
        self.assertEqual(r.status_code, 200, r.get_json())
        itens = r.get_json()['quote']['items']
        self.assertEqual([(x['qty'], x['price']) for x in itens], [
            ('4', '70,00'), ('2', '35,00'), ('4', '15,00'),
        ])
        self.assertEqual(itens[0]['source_code'], '587743')
        self.assertEqual(r.get_json()['quote']['plate'], 'UBE3C71')
        self.assertEqual(r.get_json()['quote']['supplier'], 'BF CAR CENTRO AUTOMOTIVO LTDA')
        self.assertIn('DIANTEIRA SAMPEL', itens[1]['name'])

    def test_criacao_os_valida_e_enfileirada(self):
        r = self.post('/api/maintenance/create-os', {
            'plate': 'tay-7d45',
            'supplier': 'Fornecedor USES',
            'classification': '31301001 - Manutenção/Revisao -> Benali Rent',
            'items': [{'name': 'Filtro de Oleo', 'qty': '1', 'price': '35,00'}],
        })
        self.assertEqual(r.status_code, 200)
        self.assertEqual(chamadas[-1][0], 'uses_os')
        self.assertEqual(chamadas[-1][1][0]['plate'], 'TAY7D45')

    def test_os_preserva_duas_linhas_de_mao_de_obra(self):
        r = self.post('/api/maintenance/create-os', {
            'plate': 'TAY7D45',
            'supplier': 'Fornecedor USES',
            'classification': '31301001 - Manutenção/Revisao -> Benali Rent',
            'items': [
                {'name': 'Mao de Obra', 'qty': '1', 'price': '350,00'},
                {'name': 'Mao de Obra', 'qty': '1', 'price': '120,00'},
            ],
        })
        self.assertEqual(r.status_code, 200, r.get_json())
        itens = chamadas[-1][1][0]['items']
        self.assertEqual(len(itens), 2)
        self.assertEqual([x['price'] for x in itens], ['350,00', '120,00'])


class TestFilaEVazamentos(Base):
    def test_api_nao_expoe_caminho_do_disco(self):
        pdf = os.path.join(_tmp, 'storage', 'downloads', 'x.pdf')
        os.makedirs(os.path.dirname(pdf), exist_ok=True)
        with open(pdf, 'wb') as f:
            f.write(b'%PDF-1.4 teste')
        tid = tm.create_task('crlv_detran', params={'placa': 'TAY7D45', 'renavam': '01423266673'})
        tm.set_task_completed(tid, 'ok', result={'arquivo': pdf}, artifact_path=pdf)

        corpo = self.c.get(f'/api/tasks/{tid}', headers=OK).get_json()['task']
        self.assertTrue(corpo['has_artifact'])
        self.assertNotIn('artifact_path', corpo)
        self.assertNotIn(_tmp, str(corpo))

        lista = self.c.get('/api/tasks?type=crlv_detran', headers=OK).get_json()['tasks']
        self.assertNotIn(_tmp, str(lista))

        dl = self.c.get(f'/api/tasks/{tid}/download', headers=OK)
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(dl.mimetype, 'application/pdf')
        self.assertIn('CRLV-e_TAY7D45.pdf', dl.headers['Content-Disposition'])
        dl.close()

    def test_reinicio_marca_tarefas_orfas_como_falhas(self):
        t1 = tm.create_task('vex_sync', params={})
        t2 = tm.create_task('lote_manual', params={})
        tm.set_task_running(t2)
        tm.init_db()  # o que acontece ao subir o servidor de novo
        for t in (t1, t2):
            tarefa = tm.get_task(t)
            self.assertEqual(tarefa['status'], 'FAILED')
            self.assertIn('reiniciado', tarefa['progress_msg'])

    def test_debug_da_falha_e_preservado(self):
        origem = tempfile.mkdtemp()
        os.makedirs(os.path.join(origem, 'debug'))
        with open(os.path.join(origem, 'debug', 'erro.png'), 'wb') as f:
            f.write(b'png')
        destino = tm.preservar_debug('crlv_teste123', origem)
        self.assertTrue(os.path.isfile(os.path.join(destino, 'erro.png')))

    def test_cors_so_para_origem_autorizada(self):
        ok = self.c.get('/health', headers={'Origin': 'https://jrsistemas.netlify.app'})
        self.assertEqual(ok.headers.get('Access-Control-Allow-Origin'), 'https://jrsistemas.netlify.app')
        mau = self.c.get('/health', headers={'Origin': 'https://site-malicioso.example'})
        self.assertIsNone(mau.headers.get('Access-Control-Allow-Origin'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
