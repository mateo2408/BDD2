-- SQL Server setup only; the Flask application now uses MongoDB Atlas.
-- Run in SQLCMD mode and provide CatequesisPassword outside this file.
-- Do not put a real password in this script or commit it to source control.
USE master;
GO

DECLARE @password NVARCHAR(128) = N'$(CatequesisPassword)';
IF @password = N'$(CatequesisPassword)' OR @password = N''
    THROW 50000, 'Define la variable SQLCMD CatequesisPassword antes de ejecutar.', 1;
IF CHARINDEX(N'''', @password) > 0
    THROW 50001, 'La contraseña SQL no debe contener comillas simples.', 1;

IF SUSER_ID(N'Catequesis') IS NULL
BEGIN
    DECLARE @create_login NVARCHAR(MAX) =
        N'CREATE LOGIN [Catequesis] WITH PASSWORD = ' +
        QUOTENAME(@password, N'''') +
        N', DEFAULT_DATABASE = [Catequesis]';
    EXEC sys.sp_executesql @create_login;
END;
GO

GRANT CONNECT SQL TO [Catequesis];
GO

USE [Catequesis];
GO

IF DATABASE_PRINCIPAL_ID(N'Catequesis') IS NULL
    CREATE USER [Catequesis] FOR LOGIN [Catequesis];
GO

ALTER ROLE db_datareader ADD MEMBER [Catequesis];
GO
ALTER ROLE db_datawriter ADD MEMBER [Catequesis];
GO
