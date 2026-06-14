# Grammar

This file outlines the rough grammar of My Own Config Language (MOCL).

## Tables

Tables are directly converted to HashMaps / Dictionaries.

```MOCL

table_name {
  field1 = ...,
  field2 = ...,

  inner_table {

  },
  ...
}
```

## Comments

Comments are very flexible, purely because I don't care.

```MOCL
// this is a comment
; this is also a comment
# this is also a comment
```

## Datatypes

```MOCL
string := "hello world"
int := 100
float := 123.45
bool := true | false
list := [a b c ...]
table {
  ...
}
binop := datatype [+ - * /] datatype
```

Expressions can be binary operations on other datatypes or can consist of table
paths.

Table paths look like `parent.child.field` and support for accessing fields by
relative scopes will be added
