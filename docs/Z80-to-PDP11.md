# Маппинг регистров и команд при портировании с процессора Z80 на PDP-11

## Registers mapping

| Z80 | PDP-11 |
|-----|--------|
| A   | R0     |
| BC  | R1     |
| DE  | R2     |
| HL  | R3     |
| IX  | R4     |
| IY  | R5     |

Use this mapping as a suggestion, not a strict rule.
On PDP-11 all R0-R5 are generic purpose registers.

## Typical commands mapping

| Z80            | PDP-11                          |
|----------------|---------------------------------|
| `JP addr`      | `JMP addr` / `BR addr`          |
| `JR addr`      | `BR addr` / `JMP addr`          |
| `JR C, addr`   | `BLO addr`                      |
| `JR NC, addr`  | `BHIS addr`                     |
| `JR Z, addr`   | `BEQ addr`                      |
| `JR NZ, addr`  | `BNE addr`                      |
| `CP $xx`       | `CMP R0, #xx` / `CMPB R0, #xx` |
| `SRL xx`       | `ASR xx`                        |
| `PUSH rr`      | `MOV rr, -(SP)`                 |
| `POP rr`       | `MOV (SP)+, rr`                 |
| `RET`          | `RETURN`                        |

### Bit manipulation

| Z80        | PDP-11          |
|------------|-----------------|
| `BIT 0,A`  | `BIT #1, R0`    |
| `BIT 1,A`  | `BIT #2, R0`    |
| `BIT 2,A`  | `BIT #4, R0`    |
| `BIT 3,A`  | `BIT #8., R0`   |
| `BIT 4,A`  | `BIT #16., R0`  |
| `BIT 5,A`  | `BIT #32., R0`  |
| `BIT 6,A`  | `BIT #64., R0`  |
| `BIT 7,A`  | `BIT #128., R0` |
| `SET 0,A`  | `BIS #1, R0`    |
| ...        | ...             |
| `SET 7,A`  | `BIS #128., R0` |
| `RES 0,A`  | `BIC #1, R0`    |
| ...        | ...             |
| `RES 7,A`  | `BIC #128., R0` |


### DJNZ loop

```asm
1$:
        ...
        SOB     R1, 1$
```

### LDI

```asm
        MOVB    (R3)+, (R2)+
        DEC     R1
```

### LDIR

```asm
        MOV     #LDB05, R3              ; LD HL,$DB05
        MOV     #LEB00, R2              ; LD DE,$EB00
        MOV     #4096., R1              ; LD BC,$1000
1$:     MOVB    (R3)+, (R2)+            ; LDIR
        SOB     R1, 1$
```

### LDD

```asm
        MOVB    (R3), (R2)
        DEC     R3
        DEC     R2
        DEC     R1
```

### LDDR

```asm
1$:     MOVB    (R3), (R2)
        DEC     R3
        DEC     R2
        SOB     R1, 1$
```

Более короткий вариант; R3 и R2 нужно предварительно увеличить на единицу:

```asm
1$:     MOVB    -(R3), -(R2)
        SOB     R1, 1$
```

### EX DE,HL

Через регистр R5, который обычно не занят:

```asm
        MOV     R3, R5
        MOV     R2, R3
        MOV     R5, R2
```

Тремя XOR:

```asm
        XOR     R3, R2
        XOR     R2, R3
        XOR     R3, R2
```

### Чтение DE из (HL)

Для случая когда в HL может быть нечётный адрес:

```asm
        CLR     R2
        BISB    R2, (R3)+               ; LD E,(HL) / INC HL
        SWAB    R2
        BISB    R2, (R3)                ; LD D,(HL)
        SWAB    R2
```

---

## Pitfalls and tips

### MOVB sign-extends into a register

`MOVB mem, Rn` fills the low byte and **sign-extends** into the high byte.
For an unsigned byte load, always clear the register first:

```asm
; Wrong -- sign-extends if bit 7 is set:
        MOVB    PlanetEconomy, R0

; Correct -- zero-extends (unsigned):
        CLR     R0
        BISB    PlanetEconomy, R0
```

### BIC / BIS clobber the Carry flag

`BIC` and `BIS` clear C unconditionally. Z80 code that chains arithmetic
through carry (ADC / SBC / RL / RR sequences) cannot be ported directly
when BIC or BIS appears in the middle. Save carry to an explicit variable:

```asm
; Emulate Z80 carry saved across BIC/BIS:
        CLR     R2                      ; carry = 0
        BIT     #200, R0               ; test bit 7
        BEQ     1$
        INC     R2                      ; carry = 1
1$:     BIC     #177400, R0            ; now safe to use BIC
        ADD     R2, R0                  ; add saved carry
```

### Default radix is octal

macro11 defaults to **octal**.
Append `.` for a decimal literal: `#128.` = 0x80.

Hex Z80 comments map like this:

| Z80 (hex) | macro11 literal | decimal |
|-----------|-----------------|---------|
| 0x70      | 160             | 112.    |
| 0x80      | 200             | 128.    |
| 0xFF      | 377             | 255.    |

### Inline data after CALL must be .WORD

Z80 code often places inline bytes directly after `CALL`/`RST`.
On PDP-11 the PC is always word-aligned, so inline data must be `.WORD`:

```asm
; Z80:
        CALL    PrintSymbol
        .BYTE   '('             ; inline byte argument

; PDP-11:
        CALL    PrintSymbol_SP
        .WORD   050             ; '(' = 0x28, octal 050 -- must be a full word
```

The callee reads the return address from the stack, dereferences it to get
the argument, advances the return address by 2, then returns.

### Accessing the high byte of a register -- SWAB

Z80 code accesses H and L as independent 8-bit registers.
On PDP-11, HL maps to R3 (one 16-bit register). Use `SWAB` to bring the
high byte into the low position for byte operations:

```asm
; Z80: LD A, H  (get high byte of HL)
        SWAB    R3              ; high <-> low
        CLR     R0
        BISB    R3, R0          ; R0 = former H (unsigned)
        SWAB    R3              ; restore

; Or just mask after SWAB if you don't need the original order preserved:
        MOV     R3, R0
        SWAB    R0
        BIC     #177400, R0     ; R0 = high byte of R3
```

### SOB range limit

`SOB Rn, label` (= Z80 `DJNZ`) can only reach **64 words backward**.
For longer loops use `DEC` + `BNE`:

```asm
1$:     ...
        DEC     R1
        BNE     1$
```

### Logical right shift (Z80 SRL)

`ASR` is arithmetic (sign-fills). For logical right shift, mask afterward:

```asm
; Z80: SRL A  (shift right, zero-fill)
        ASR     R0
        BIC     #100000, R0     ; clear bit 15 (sign copy)
; Or, if working only with low byte:
        BIC     #177400, R0     ; keep low 8 bits only after ASR
```
