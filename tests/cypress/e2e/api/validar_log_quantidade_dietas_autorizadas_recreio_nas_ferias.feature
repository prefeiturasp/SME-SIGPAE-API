# language: pt
@log_quantidade_dietas_autorizadas_recreio_nas_ferias
Funcionalidade: Validar logs de quantidade de dietas no Recreio nas Ferias autorizadas por perfil
  
  @perfis_log_dietas_recreio @perfil_coordenador_logistica
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil COORDENADOR_LOGISTICA
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "COORDENADOR_LOGISTICA"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_coordenador_codae_dilog_logistica
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil COORDENADOR_CODAE_DILOG_LOGISTICA
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "COORDENADOR_CODAE_DILOG_LOGISTICA"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_coordenador_supervisao_nutricao
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil COORDENADOR_SUPERVISAO_NUTRICAO
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "COORDENADOR_SUPERVISAO_NUTRICAO"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_dilog_cronograma
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil DILOG_CRONOGRAMA
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "DILOG_CRONOGRAMA"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_dilog_qualidade
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil DILOG_QUALIDADE
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "DILOG_QUALIDADE"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_abastecimento
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil ABASTECIMENTO
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "ABASTECIMENTO"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_diretor_ue
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil DIRETOR_UE
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "DIRETOR_UE"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_codae
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil CODAE
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "CODAE"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_gpcodae
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil GPCODAE
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "GPCODAE"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_dre
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil DRE
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "DRE"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_classificacoes_dieta
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil CLASSIFICACOES_DIETA
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "CLASSIFICACOES_DIETA"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_usuario_escola_cei_admin
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil USUARIO_ESCOLA_CEI_ADMIN
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "USUARIO_ESCOLA_CEI_ADMIN"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_medicao
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil MEDICAO
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "MEDICAO"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_distribuidor
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil DISTRIBUIDOR
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "DISTRIBUIDOR"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_emef
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil EMEF
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "EMEF"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_cemei
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil CEMEI
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "CEMEI"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_cei
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil CEI
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "CEI"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_cci
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil CCI
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "CCI"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_dilog_diretoria
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil DILOG_DIRETORIA
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "DILOG_DIRETORIA"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @perfis_log_dietas_recreio @perfil_administrador_empresa
  Cenario: Consultar logs de dietas no Recreio nas Ferias com perfil ADMINISTRADOR_EMPRESA
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias autorizadas com perfil "ADMINISTRADOR_EMPRESA"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao

  @autenticacao_log_dietas_recreio
  Esquema do Cenario: Exigir autenticacao para consultar logs de dietas no Recreio nas Ferias
    Quando consulto logs de quantidade de dietas no Recreio nas Ferias com acesso "<acesso>"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 401
    Exemplos:
      | acesso |
      | ausente |
      | invalido |

  @metodos_log_dietas_recreio @perfil_medicao
  Esquema do Cenario: Rejeitar metodos de escrita nos logs de dietas no Recreio nas Ferias
    Quando executo metodo "<metodo>" nao publicado nos logs de dietas no Recreio nas Ferias com perfil "MEDICAO"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 405
    Exemplos:
      | metodo |
      | POST |
      | PUT |
      | PATCH |
      | DELETE |

  @filtros_log_dietas_recreio @perfil_emef
  Esquema do Cenario: Consultar logs de dietas no Recreio nas Ferias sem correspondencia
    Quando filtro logs de dietas no Recreio nas Ferias pelo campo "<campo>" com valor "<valor>" e perfil "EMEF"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 200
    E os logs de dietas no Recreio nas Ferias retornam lista vazia
    Exemplos:
      | campo | valor |
      | escola_uuid | 00000000-0000-0000-0000-000000000000 |
      | mes | 02 |
      | ano | 1900 |

  @filtros_log_dietas_recreio @perfil_emef
  Esquema do Cenario: Rejeitar filtros UUID malformados
    Quando filtro logs de dietas no Recreio nas Ferias pelo campo "<campo>" com valor "uuid-invalido" e perfil "EMEF"
    Entao logs de quantidade de dietas no Recreio nas Ferias autorizadas retorna status 400
    E os logs de dietas no Recreio nas Ferias informam erro no filtro UUID
    Exemplos:
      | campo |
      | escola_uuid |

