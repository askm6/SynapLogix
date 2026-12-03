-- Class script of BDIADelivery for SQL Server, as supplied (Scripts/SQLServer.txt).
-- Reference for the schema only: its data section generates random values (NEWID) on every run.
-- The team database is the class backup BDIADelivery_SQLServer.bak (see database/README.md).

CREATE DATABASE BDIADelivery;
GO

USE BDIADelivery;
GO

/* ==========================================
CLIENTES
========================================== */
CREATE TABLE Clientes (
    IdCliente INT IDENTITY(1,1) PRIMARY KEY,
    Nombre VARCHAR(150) NOT NULL,
    CIF VARCHAR(20) UNIQUE,
    Telefono VARCHAR(20),
    Email VARCHAR(150)
);
GO

/* ==========================================
PROVINCIAS
========================================== */
CREATE TABLE Provincias (
    IdProvincia INT IDENTITY(1,1) PRIMARY KEY,
    Nombre VARCHAR(150) NOT NULL
);
GO

/* ==========================================
DESTINOS DE ENTREGA
========================================== */
CREATE TABLE Destinos (
    IdDestino INT IDENTITY(1,1) PRIMARY KEY,
    Direccion VARCHAR(200) NOT NULL,
    Ciudad VARCHAR(100) NOT NULL,
    IdProvincia INT,
    Pais VARCHAR(50) NOT NULL,
    CodigoPostal VARCHAR(10),
    Latitud DECIMAL(10,7),
    Longitud DECIMAL(10,7),
    Coordenadas GEOGRAPHY NOT NULL,
    CONSTRAINT FK_Destinos_Provincias FOREIGN KEY (IdProvincia) REFERENCES Provincias(IdProvincia)
);
GO

/* ==========================================
PRODUCTOS
========================================== */
CREATE TABLE Productos (
    IdProducto INT IDENTITY(1,1) PRIMARY KEY,
    Nombre VARCHAR(150) NOT NULL,
    PrecioVenta DECIMAL(10,2) NOT NULL,
    TiempoFabricacionMedioDias INT NOT NULL CHECK (TiempoFabricacionMedioDias >= 0),
    CaducidadDias INT NOT NULL CHECK (CaducidadDias > 0)
);
GO

/* ==========================================
PEDIDOS
========================================== */
CREATE TABLE Pedidos (
    IdPedido BIGINT IDENTITY(1,1) PRIMARY KEY,
    FechaPedido DATETIME NOT NULL DEFAULT GETDATE(),
    IdCliente INT NOT NULL,
    IdDestino INT NOT NULL,
    CONSTRAINT FK_Pedidos_Clientes FOREIGN KEY (IdCliente) REFERENCES Clientes(IdCliente),
    CONSTRAINT FK_Pedidos_Destinos FOREIGN KEY (IdDestino) REFERENCES Destinos(IdDestino)
);
GO

/* ==========================================
LINEAS DE PEDIDO
========================================== */
CREATE TABLE LineasPedido (
    IdPedido BIGINT NOT NULL,
    NumeroLinea SMALLINT NOT NULL,
    IdProducto INT NOT NULL,
    Cantidad SMALLINT NOT NULL CHECK (Cantidad BETWEEN 1 AND 500),
    PRIMARY KEY (IdPedido, NumeroLinea),
    CONSTRAINT FK_LineasPedido_Pedido FOREIGN KEY (IdPedido) REFERENCES Pedidos(IdPedido),
    CONSTRAINT FK_LineasPedido_Producto FOREIGN KEY (IdProducto) REFERENCES Productos(IdProducto)
);
GO

INSERT INTO Provincias (Nombre)
VALUES
('Álava'),('Albacete'),('Alicante'),('Almería'),('Asturias'),('Ávila'),('Badajoz'),
('Barcelona'),('Burgos'),('Cáceres'),('Cádiz'),('Cantabria'),('Castellón'),('Ciudad Real'),
('Córdoba'),('A Coruña'),('Cuenca'),('Girona'),('Granada'),('Guadalajara'),('Guipúzcoa'),
('Huelva'),('Huesca'),('Jaén'),('León'),('Lleida'),('Lugo'),('Madrid'),('Málaga'),
('Murcia'),('Navarra'),('Ourense'),('Palencia'),('Pontevedra'),('La Rioja'),('Salamanca'),
('Segovia'),('Sevilla'),('Soria'),('Tarragona'),('Teruel'),('Toledo'),('Valencia'),
('Valladolid'),('Vizcaya'),('Zamora'),('Zaragoza');
GO

/* CLIENTES */
;WITH Numeros AS
(
    SELECT TOP (500) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS N
    FROM sys.objects a CROSS JOIN sys.objects b
)
INSERT INTO Clientes (Nombre, CIF, Telefono, Email)
SELECT
    'Distribuciones Alimentarias ' + CAST(N AS VARCHAR(10)),
    'B' + RIGHT('00000000' + CAST(N AS VARCHAR(8)), 8),
    '6' + RIGHT('00000000' + CAST(ABS(CHECKSUM(NEWID())) % 100000000 AS VARCHAR(8)), 8),
    'cliente' + CAST(N AS VARCHAR(10)) + '@empresa.com'
FROM Numeros;
GO

/* DESTINOS */
DECLARE @CentrosProvincias TABLE (
    Nombre     VARCHAR(150) PRIMARY KEY,
    LatCentro  DECIMAL(10,7) NOT NULL,
    LonCentro  DECIMAL(10,7) NOT NULL,
    Radio      DECIMAL(10,7) NOT NULL
);

INSERT INTO @CentrosProvincias (Nombre, LatCentro, LonCentro, Radio)
VALUES
('Álava',       42.8467, -2.6716, 0.10), ('Albacete',    38.9000, -1.9000, 0.25),
('Alicante',    38.5500, -0.6500, 0.12), ('Almería',     37.1800, -2.3500, 0.15),
('Asturias',    43.2500, -5.8500, 0.12), ('Ávila',       40.6000, -4.9000, 0.20),
('Badajoz',     38.7500, -6.1000, 0.25), ('Barcelona',   41.7000,  1.8500, 0.15),
('Burgos',      42.3500, -3.7000, 0.25), ('Cáceres',     39.6500, -6.1500, 0.25),
('Cádiz',       36.6800, -5.7500, 0.12), ('Cantabria',   43.1500, -4.0500, 0.10),
('Castellón',   40.2500, -0.2500, 0.15), ('Ciudad Real', 38.9500, -3.9000, 0.25),
('Córdoba',     37.9500, -4.7500, 0.20), ('A Coruña',    43.0500, -8.3500, 0.12),
('Cuenca',      40.0500, -2.1500, 0.25), ('Girona',      42.0500,  2.7000, 0.12),
('Granada',     37.2500, -3.4500, 0.18), ('Guadalajara', 40.8000, -2.6500, 0.20),
('Guipúzcoa',   43.1000, -2.1800, 0.08), ('Huelva',      37.6500, -6.7500, 0.15),
('Huesca',      42.1000, -0.1500, 0.18), ('Jaén',        37.9500, -3.5500, 0.20),
('León',        42.6000, -5.6500, 0.20), ('Lleida',      41.8000,  0.9000, 0.18),
('Lugo',        42.9500, -7.5000, 0.18), ('Madrid',      40.4200, -3.7000, 0.18),
('Málaga',      37.0000, -4.6500, 0.12), ('Murcia',      38.0800, -1.5500, 0.15),
('Navarra',     42.6500, -1.6500, 0.15), ('Ourense',     42.3000, -7.6500, 0.15),
('Palencia',    42.2500, -4.5500, 0.18), ('Pontevedra',  42.6000, -8.3000, 0.10),
('La Rioja',    42.3500, -2.4500, 0.12), ('Salamanca',   40.8500, -5.8500, 0.20),
('Segovia',     41.0500, -4.1000, 0.15), ('Sevilla',     37.4500, -5.6500, 0.20),
('Soria',       41.7000, -2.5000, 0.20), ('Tarragona',   41.2500,  0.9000, 0.12),
('Teruel',      40.5500, -0.9500, 0.25), ('Toledo',      39.8500, -4.1500, 0.20),
('Valencia',    39.4500, -0.8500, 0.15), ('Valladolid',  41.6500, -4.7500, 0.18),
('Vizcaya',     43.2000, -2.7500, 0.08), ('Zamora',      41.6000, -5.8000, 0.18),
('Zaragoza',    41.6000, -0.9500, 0.25);

DECLARE @DestinosTemp TABLE (
    Direccion    VARCHAR(200),
    Ciudad       VARCHAR(100),
    IdProvincia  INT,
    Pais         VARCHAR(50),
    CodigoPostal VARCHAR(10),
    Latitud      DECIMAL(10,7),
    Longitud     DECIMAL(10,7)
);

;WITH Numeros AS
(
    SELECT TOP (1500) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS N
    FROM sys.objects a CROSS JOIN sys.objects b
)
INSERT INTO @DestinosTemp (Direccion, Ciudad, IdProvincia, Pais, CodigoPostal, Latitud, Longitud)
SELECT
    'Calle ' + CAST(N.N AS VARCHAR(10)),
    'Ciudad ' + CAST(N.N AS VARCHAR(10)),
    P.IdProvincia,
    'España',
    RIGHT('00000' + CAST(ABS(CHECKSUM(NEWID())) % 99999 AS VARCHAR(5)), 5),
    CAST(CP.LatCentro + (((RAND(CHECKSUM(NEWID())) * 2.0) - 1.0) * CP.Radio) AS DECIMAL(10,7)),
    CAST(CP.LonCentro + (((RAND(CHECKSUM(NEWID())) * 2.0) - 1.0) * CP.Radio) AS DECIMAL(10,7))
FROM Numeros N
JOIN Provincias P ON P.IdProvincia = ((N.N - 1) % 47) + 1
JOIN @CentrosProvincias CP ON CP.Nombre = P.Nombre;

INSERT INTO Destinos (Direccion, Ciudad, IdProvincia, Pais, CodigoPostal, Latitud, Longitud, Coordenadas)
SELECT
    Direccion, Ciudad, IdProvincia, Pais, CodigoPostal, Latitud, Longitud,
    geography::Point(Latitud, Longitud, 4326)
FROM @DestinosTemp;
GO

/* PRODUCTOS */
;WITH Numeros AS
(
    SELECT TOP (10000) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS N
    FROM sys.objects a CROSS JOIN sys.objects b
)
INSERT INTO Productos (Nombre, PrecioVenta, TiempoFabricacionMedioDias, CaducidadDias)
SELECT
    CASE N % 10
        WHEN 0 THEN 'Yogur Natural ' WHEN 1 THEN 'Leche Entera ' WHEN 2 THEN 'Queso Semicurado '
        WHEN 3 THEN 'Fuet Extra '    WHEN 4 THEN 'Jamón Cocido ' WHEN 5 THEN 'Croquetas Congeladas '
        WHEN 6 THEN 'Tomate Triturado ' WHEN 7 THEN 'Pizza Refrigerada ' WHEN 8 THEN 'Gazpacho Fresco '
        ELSE 'Ensalada Preparada '
    END + CAST(N AS VARCHAR(10)),
    CAST(1 + (ABS(CHECKSUM(NEWID())) % 2000) / 100.0 AS DECIMAL(10,2)),
    1 + ABS(CHECKSUM(NEWID())) % 15,
    CASE N % 10
        WHEN 0 THEN 30  WHEN 1 THEN 15  WHEN 2 THEN 120 WHEN 3 THEN 90 WHEN 4 THEN 45
        WHEN 5 THEN 365 WHEN 6 THEN 730 WHEN 7 THEN 20  WHEN 8 THEN 10 ELSE 7
    END
FROM Numeros;
GO

/* PEDIDOS */
;WITH Numeros AS
(
    SELECT TOP (5000) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS N
    FROM sys.objects a CROSS JOIN sys.objects b
)
INSERT INTO Pedidos (FechaPedido, IdCliente, IdDestino)
SELECT
    GETDATE(),
    1 + ABS(CHECKSUM(NEWID())) % 500,
    1 + ABS(CHECKSUM(NEWID())) % 1500
FROM Numeros;
GO

/* LINEAS DE PEDIDO */
;WITH Lineas AS
(
    SELECT TOP (200) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS NumeroLinea
    FROM sys.objects a CROSS JOIN sys.objects b
)
INSERT INTO LineasPedido (IdPedido, NumeroLinea, IdProducto, Cantidad)
SELECT
    P.IdPedido,
    L.NumeroLinea,
    1 + ABS(CHECKSUM(NEWID())) % 1000,
    CASE
        WHEN ABS(CHECKSUM(NEWID())) % 100 < 60 THEN 1 + ABS(CHECKSUM(NEWID())) % 25
        WHEN ABS(CHECKSUM(NEWID())) % 100 < 90 THEN 25 + ABS(CHECKSUM(NEWID())) % 100
        ELSE 125 + ABS(CHECKSUM(NEWID())) % 376
    END
FROM Pedidos P
CROSS JOIN Lineas L;
GO

/* COMPROBACIONES */
SELECT * FROM LineasPedido WHERE IdProducto NOT IN (SELECT IdProducto FROM Productos);