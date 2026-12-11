"""11/12/2026: motivo real do pedido pendente do Odonto Premium (tela pr_BaixaPedidoPendente do Legado)."""
import unittest

import pedidos_situacao as ps

HTML = """<input id="_70706293" type="checkbox" onclick="marcarControles(this)"> <strong>Titular: | Excluir pedido </strong>
<b style="color:red">TITULAR: &nbsp; RAFAEL DE SOUZA MOTA</b> <label>DATA INICIO: 08/12/2026</label>
- <b>CPF:</b> 117.612.037-97 - <b>Proposta</b> 70706293
<strong><b>- PENDÊNCIA NA DOCUMENTAÇÃO: </b><b>145 - EXISTE PENDENCIA VINCULADA A ESTE PEDIDO<br></b></strong>
<strong>Dependentes: | Excluir pedido</strong>
<b style="color:red">DEPENDENTE: &nbsp; VALERIA MARIA DA SILVA</b><br> <label>Data de início: 08/12/2026 </label>
- <b>CPF:</b> 222.222.222-22<br> <strong>- PENDÊNCIA NA DOCUMENTAÇÃO: <b>373 - JA EXISTE UM BENEFICIARIO DEPENDENTE NA BASE
COM ESSE CPF, MAS COM DATA DE NASCIMENTO DIFERENTE<br></b></strong> Hapvida Institucional Rodapé"""


class PendentesLegado(unittest.TestCase):
    def test_motivo_por_vida_e_pedido(self):
        m = {x["cpf"]: x for x in ps.pendentes_legado(HTML)}
        self.assertEqual(m["11761203797"]["controle"], "70706293")
        self.assertTrue(m["11761203797"]["motivo"].startswith("145"))
        v = m["22222222222"]
        self.assertEqual((v["nome"], v["inicio"], v["titular"]), ("VALERIA MARIA DA SILVA", "08/12/2026", "11761203797"))
        self.assertTrue(v["motivo"].startswith("373"))
        self.assertNotIn("Institucional", v["motivo"])


if __name__ == "__main__":
    unittest.main()
