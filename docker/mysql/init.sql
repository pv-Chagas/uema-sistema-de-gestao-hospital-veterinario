-- Executado na primeira inicialização do contêiner MySQL.
-- Permite ao usuário da aplicação criar o banco de testes do Django (test_hvu).
GRANT ALL PRIVILEGES ON `test_hvu`.* TO 'hvu'@'%';
FLUSH PRIVILEGES;
