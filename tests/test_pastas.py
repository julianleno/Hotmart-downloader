import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hotmark import pasta_da_aula


def test_pastas_iguais_ao_hotmark():
    mod = {'name': 'FIM DE ANO OURO 2024!', 'order': 7}
    lesson = {'title': 'Comece por aqui!', 'order': 2}
    assert pasta_da_aula('Cursos/x', mod, 7, lesson, 2) == (
        os.path.join('Cursos/x', '07_FIM DE ANO OURO 2024!', '02_Comece por aqui!'),
        'Comece por aqui!',
    )


def test_modulo_com_numero_no_nome():
    mod = {'name': '03 - Vendas', 'order': 3}
    lesson = {'title': 'Aula 1'}
    assert pasta_da_aula('C', mod, 3, lesson, 5) == (os.path.join('C', '03_Vendas', '05_Aula 1'), 'Aula 1')
