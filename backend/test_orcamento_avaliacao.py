"""Testes locais das verificações do avaliador de orçamentos."""
import unittest

from avaliar_orcamentos import validar_resultado


class AvaliacaoTest(unittest.TestCase):
    def resultado(self):
        return {
            'plate': 'ABC1D23', 'supplier': 'Oficina Exemplo',
            'items': [{'name': 'Filtro', 'qty': '2', 'price': '15,00',
                       'line_total': '30,00', 'line_validated': True}],
            'total': 30, 'calculated_total': 30, 'total_informado': True,
            'confidence': 1, 'needs_review': False, 'warnings': [],
        }

    def test_resultado_conciliado(self):
        self.assertEqual(validar_resultado(self.resultado()), [])

    def test_linha_marcada_valida_com_valor_incorreto(self):
        resultado = self.resultado()
        resultado['items'][0]['price'] = '16,00'
        resultado['needs_review'] = True
        self.assertTrue(any('sem conciliação' in e for e in validar_resultado(resultado)))

    def test_campo_incompleto_exige_revisao(self):
        resultado = self.resultado()
        resultado['items'][0].update(qty='', line_validated=False)
        self.assertTrue(validar_resultado(resultado))
        resultado['needs_review'] = True
        self.assertEqual(validar_resultado(resultado), [])

    def test_total_e_confianca_sem_revisao(self):
        resultado = self.resultado()
        resultado.update(total=40, confidence=.5)
        erros = validar_resultado(resultado)
        self.assertTrue(any('total informado divergente' in e for e in erros))
        self.assertTrue(any('baixa confiança' in e for e in erros))

    def test_soma_calculada_incorreta(self):
        resultado = self.resultado()
        resultado['calculated_total'] = 31
        self.assertTrue(any('soma das linhas' in e for e in validar_resultado(resultado)))


if __name__ == '__main__':
    unittest.main()
