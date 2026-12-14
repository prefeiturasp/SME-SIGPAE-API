# language: pt
@login_api
Funcionalidade: Validar autenticacao da API por perfil

  @perfis_login @perfil_coordenador_logistica
  Cenario: Autenticar na API com perfil COORDENADOR_LOGISTICA
    Quando realizo login da API com perfil "COORDENADOR_LOGISTICA"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_coordenador_codae_dilog_logistica
  Cenario: Autenticar na API com perfil COORDENADOR_CODAE_DILOG_LOGISTICA
    Quando realizo login da API com perfil "COORDENADOR_CODAE_DILOG_LOGISTICA"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_coordenador_supervisao_nutricao
  Cenario: Autenticar na API com perfil COORDENADOR_SUPERVISAO_NUTRICAO
    Quando realizo login da API com perfil "COORDENADOR_SUPERVISAO_NUTRICAO"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_dilog_cronograma
  Cenario: Autenticar na API com perfil DILOG_CRONOGRAMA
    Quando realizo login da API com perfil "DILOG_CRONOGRAMA"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_dilog_qualidade
  Cenario: Autenticar na API com perfil DILOG_QUALIDADE
    Quando realizo login da API com perfil "DILOG_QUALIDADE"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_abastecimento
  Cenario: Autenticar na API com perfil ABASTECIMENTO
    Quando realizo login da API com perfil "ABASTECIMENTO"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_diretor_ue
  Cenario: Autenticar na API com perfil DIRETOR_UE
    Quando realizo login da API com perfil "DIRETOR_UE"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_codae
  Cenario: Autenticar na API com perfil CODAE
    Quando realizo login da API com perfil "CODAE"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_gpcodae
  Cenario: Autenticar na API com perfil GPCODAE
    Quando realizo login da API com perfil "GPCODAE"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_dre
  Cenario: Autenticar na API com perfil DRE
    Quando realizo login da API com perfil "DRE"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_classificacoes_dieta
  Cenario: Autenticar na API com perfil CLASSIFICACOES_DIETA
    Quando realizo login da API com perfil "CLASSIFICACOES_DIETA"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_usuario_escola_cei_admin
  Cenario: Autenticar na API com perfil USUARIO_ESCOLA_CEI_ADMIN
    Quando realizo login da API com perfil "USUARIO_ESCOLA_CEI_ADMIN"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_medicao
  Cenario: Autenticar na API com perfil MEDICAO
    Quando realizo login da API com perfil "MEDICAO"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_distribuidor
  Cenario: Autenticar na API com perfil DISTRIBUIDOR
    Quando realizo login da API com perfil "DISTRIBUIDOR"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_emef
  Cenario: Autenticar na API com perfil EMEF
    Quando realizo login da API com perfil "EMEF"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_cemei
  Cenario: Autenticar na API com perfil CEMEI
    Quando realizo login da API com perfil "CEMEI"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_cei
  Cenario: Autenticar na API com perfil CEI
    Quando realizo login da API com perfil "CEI"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_cci
  Cenario: Autenticar na API com perfil CCI
    Quando realizo login da API com perfil "CCI"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_dilog_diretoria
  Cenario: Autenticar na API com perfil DILOG_DIRETORIA
    Quando realizo login da API com perfil "DILOG_DIRETORIA"
    Entao o login da API deve retornar status 200 e token de acesso

  @perfis_login @perfil_administrador_empresa
  Cenario: Autenticar na API com perfil ADMINISTRADOR_EMPRESA
    Quando realizo login da API com perfil "ADMINISTRADOR_EMPRESA"
    Entao o login da API deve retornar status 200 e token de acesso

  Esquema do Cenario: Rejeitar dados invalidos no login
    Quando realizo login da API com dados "<caso>"
    Entao login da API rejeita a requisicao com status <status>
    Exemplos:
      | caso | status |
      | ausentes | 400 |
      | inexistentes | 401 |

  Esquema do Cenario: Rejeitar metodos nao publicados no login
    Quando acesso login da API usando metodo "<metodo>"
    Entao login da API rejeita a requisicao com status 405
    Exemplos:
      | metodo |
      | GET |
      | PUT |
      | PATCH |
      | DELETE |
