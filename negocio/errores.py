from django.core.exceptions import ValidationError


class OperacionInvalida(ValidationError):
    pass


class Conflicto(OperacionInvalida):
    pass


def texto(valor, limite=200):
    if not isinstance(valor, str) or not (limpio := valor.strip()) or len(limpio) > limite:
        raise OperacionInvalida(f"Ingresa un texto de 1 a {limite} caracteres.")
    return limpio


def entero(valor, minimo=0, maximo=999999999999):
    if type(valor) is not int or not minimo <= valor <= maximo:
        raise OperacionInvalida(f"Ingresa un entero entre {minimo} y {maximo}.")
    return valor
