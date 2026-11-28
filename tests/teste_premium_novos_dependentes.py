"""28/11/2026 (MOV-73 Roberta e Murilo no titular Cristiano; MOV-17/43/71/72): na tela Novos Dependentes a ficha aberta da
família anterior era reaproveitada e o dependente da 2ª família entrava no titular da 1ª. Cada família abre a ficha do
próprio titular."""
import sys
import unittest
from pathlib import Path

sys.path.append("/app")              # na imagem o teste roda de /app
import odonto_premium as op  # noqa: E402


class PaginaFalsa:
    def __init__(self):
        self.ficha_de = None

    def query_selector(self, sel):
        return object() if sel == "#pCpf" and self.ficha_de else None


class NovosDependentes(unittest.TestCase):
    def setUp(self):
        self.orig = (op._ficha_dependente_de_ativo, op._dependente)
        self.page = PaginaFalsa()
        self.digitados = []

        def abrir(page, menu, codigo):
            page.ficha_de = codigo
            return True

        def dep(page, d, html, alertas):
            self.digitados.append((d["cpf"], page.ficha_de))
            return "SUCESSO"
        op._ficha_dependente_de_ativo, op._dependente = abrir, dep

    def tearDown(self):
        op._ficha_dependente_de_ativo, op._dependente = self.orig

    def test_segunda_familia_abre_a_ficha_do_proprio_titular(self):
        codigos = {"05341626737": "COD_CRISTIANO", "05145215703": "COD_ANDRE"}
        op._novos_dependentes(self.page, "m?x", {"cpf": "05341626737", "deps": [{"cpf": "21886986738"}]}, Path("."), [], codigos)
        op._novos_dependentes(self.page, "m?x", {"cpf": "05145215703", "deps": [{"cpf": "16934791762"}, {"cpf": "22168821780"}]},
                              Path("."), [], codigos)
        self.assertEqual(self.digitados, [("21886986738", "COD_CRISTIANO"), ("16934791762", "COD_ANDRE"),
                                          ("22168821780", "COD_ANDRE")])


if __name__ == "__main__":
    unittest.main()
